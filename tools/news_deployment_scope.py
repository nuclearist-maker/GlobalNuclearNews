"""Validate an explicitly bounded release of paired news articles."""
import hashlib,json,re,subprocess
from html.parser import HTMLParser
from pathlib import Path,PurePosixPath
from urllib.parse import unquote,urljoin,urlsplit

# The fixed public texts of qa/deployments/current.json (2026-11-27, Codex tool review F01). The manifest generator
# (scripts/prepare_news_release.py) imports these definitions, so generator and checker cannot drift apart. A feature
# or reason outside them is refused here too: the manifest is public and must not carry a user's words or a path.
FEATURES={'assets/app.js':('English news list entries','Add the {n} new English news post(s) to the news list.'),
          'locales/ko/posts.json':('Korean news list entries','Add the Korean counterparts of the {n} new news post(s).'),
          'locales/ko/assets.json':('Korean image asset hashes','Register the images of the {n} new Korean news post(s).')}
REVISED_REASONS={'assets/app.js':'Update the English news list entries of the {n} revised news post(s).',
                 'locales/ko/posts.json':'Update the Korean news list entries of the {n} revised news post(s).',
                 'locales/ko/assets.json':'Update the image hashes of the {n} revised Korean news post(s).'}
REVISION_FEATURE='Authorized existing news revision'
REVISION_REASONS=('Authorized revision of a published article at its existing paths',)
TOOLING_REASONS=('Sync the reviewed news scope rule','Reviewed publication tooling change')
SITE='https://nuclearist-maker.github.io/GlobalNuclearNews/'

def site_path(page,value):
    """Repository path a URL written in a built page (or a list row) points at: relative paths resolved against the
    page, percent-encoding decoded, query and fragment dropped, the site prefix removed. None for another host and for
    a URL outside the site prefix (2026-11-27 workflow review F01: '/assets/...' on the same host is not a published
    path of this site, so it is no evidence that a file is used)."""
    u=urlsplit(urljoin(SITE+page,value.strip()));home=urlsplit(SITE);path=unquote(u.path)
    if u.scheme not in ('http','https') or u.netloc!=home.netloc or not path.startswith(home.path):return None
    return path[len(home.path):]

class _Images(HTMLParser):
    """Image URLs a page really uses, by the exact forms our pages have (2026-11-27 workflow re-review F02):
    <img src|srcset>, <source src|srcset>, <meta property|name = og:image content> (search_discovery.py), and
    <link rel=preload as=image href>. Any other link (a stylesheet with as=image, rel=image_src, ...) and any other
    attribute is not an image reference. Comments and text are not attributes, so a path there is no reference."""
    META=('og:image',)
    def __init__(self,page):
        super().__init__();self.page=page;self.found=set()
    def handle_starttag(self,tag,attrs):
        a={k:v for k,v in attrs if v};urls=[]
        if tag in ('img','source'):
            urls+=[a[k] for k in ('src',) if k in a]
            urls+=[part.strip().split()[0] for k in ('srcset',) if k in a for part in a[k].split(',') if part.strip()]
        elif tag=='meta' and (a.get('property') or a.get('name') or '').strip().lower() in self.META and 'content' in a:
            urls.append(a['content'])
        elif tag=='link' and a.get('rel','').lower().split()==['preload'] and a.get('as','').strip().lower()=='image' and 'href' in a:
            urls.append(a['href'])
        self.found|={site_path(self.page,u) for u in urls}
    handle_startendtag=handle_starttag

def page_images(page,text):
    parser=_Images(page);parser.feed(text);parser.close();return parser.found-{None}

ROW_IMAGE_FIELDS=('thumbnail',)  # the one image field of a list row (assets/app.js posts and locales/ko/posts.json)

def row_images(row):
    """The image a list row shows, as a repository path: only the schema's image field (`thumbnail`); never its alt
    text or any other key whose name merely contains 'image' or 'thumbnail' (F02)."""
    return {site_path('index.html',row[k]) for k in ROW_IMAGE_FIELDS if isinstance(row,dict) and isinstance(row.get(k),str)}-{None}

def frame(script):
    """assets/app.js outside its `const posts = [...]` array (code that a list update never changes)."""
    script=script.replace('\r\n','\n');head,sep,rest=script.partition('const posts = ')
    if not sep:raise ValueError('missing posts metadata prefix')
    return head,rest[json.JSONDecoder().raw_decode(rest)[1]:]

def digest(path):
    data=path.read_bytes()
    if path.suffix in {'.html','.css','.js','.json','.md','.txt','.xml','.py','.yml'}:data=data.replace(b'\r\n',b'\n')
    return hashlib.sha256(data).hexdigest()

def git(root,*args):
    # core.quotepath=false: a non-ASCII file name is listed as it is (quoted names never matched a release file)
    return subprocess.check_output(['git','-c','core.quotepath=false','-C',str(root),*args],stderr=subprocess.PIPE).decode('utf8')

IMAGE_TYPES={'.png','.webp','.avif','.jpg','.jpeg'}
REGISTERS={'assets/app.js','locales/ko/posts.json','locales/ko/assets.json'}
TOOLING='Reviewed publication tooling change'

def posts(script):
    if 'const posts = ' not in script:raise ValueError('missing posts metadata prefix')
    return json.JSONDecoder().raw_decode(script.split('const posts = ',1)[1])[0]

def scope_errors(manifest,root,site,require_proof=True):
    root=Path(root).resolve();site=Path(site);errors=[]
    def fail(message):errors.append('NEWS-DEPLOY: '+message)
    base=manifest.get('base_commit','');paths=manifest.get('new_news_paths',[])
    if manifest.get('kind')!='news-publication' or manifest.get('new_posts')!=[]:fail('invalid kind/reserved scope')
    if not re.fullmatch('[0-9a-f]{40}',base):return errors+['NEWS-DEPLOY: invalid base commit']
    revised=manifest.get('revised_news_paths',[])
    for group in (paths, revised):
        if not isinstance(group,list) or any(not isinstance(x,str) or not re.fullmatch(r'posts/news/\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.html',x) for x in group):
            return errors+['NEWS-DEPLOY: invalid news paths']
        if group!=sorted(set(group)):fail('news paths must be sorted and unique')
    allowed=set(paths)|set(revised)
    if not allowed or set(paths)&set(revised):fail('news path groups empty or overlapping')
    if paths and revised:fail('one release holds new articles or revised articles, not both')
    slugs={Path(path).stem for path in allowed}
    def owns_image(rel):
        return any(rel.startswith(prefix+slug+'/') for slug in slugs for prefix in ('assets/images/news/','assets/images/ko/news/'))
    files=manifest.get('release_files',{});features=manifest.get('changed_features',[])
    if not isinstance(files,dict) or not files:return errors+['NEWS-DEPLOY: missing release files']
    if not isinstance(features,list) or not features or any(not isinstance(x,dict) or not all(isinstance(x.get(k),str) and x[k].strip() for k in ['path','feature','reason']) for x in features):return errors+['NEWS-DEPLOY: invalid changed features']
    declared={x['path'] for x in features}
    if len(declared)!=len(features):fail('duplicate changed feature')
    count=len(paths)+len(revised)
    for x in features:  # F01: only the fixed public feature/reason texts for the role of the declared path
        p,f,r=x['path'],x['feature'],x['reason']
        if f==TOOLING:ok=r in TOOLING_REASONS
        elif p in REGISTERS:ok=f==FEATURES[p][0] and r==(FEATURES[p][1] if paths else REVISED_REASONS[p]).format(n=count)
        else:ok=f==REVISION_FEATURE and r in REVISION_REASONS and bool(revised)
        if not ok:fail('changed feature is not a fixed public text for '+p)
    try:
        git(root,'cat-file','-e',base+'^{commit}')
        old_paths=set(git(root,'ls-tree','-r','--name-only',base).splitlines())
        changed=set(git(root,'diff','--name-only',base,'--').splitlines())
        untracked=set(git(root,'ls-files','--others','--exclude-standard').splitlines())
        controlled=('posts/','assets/','locales/','tools/','.github/','docs/','policies/')
        changed|={x for x in untracked if x.startswith(controlled)}
        changed.discard('qa/deployments/current.json')
        # The coordinator manifest is verified separately by publication_release_guard.py.
        changed.discard('qa/deployments/publication.json')
        if changed!=set(files):fail('changed-file coverage mismatch: '+str(sorted(changed^set(files))))
        if not (set(files)&old_paths)<=declared:fail('existing changed files lack feature reasons')
        if not declared<=set(files):fail('feature outside release files')
        if any(not (root/x).is_file() for x in changed):fail('deletions are forbidden')
        old_news={x for x in old_paths if x.startswith('posts/news/') and x.endswith('.html') and not re.search(r'\.r\d+\.html$',x)}
        current={p.relative_to(root).as_posix() for p in (root/'posts/news').glob('*.html') if not re.search(r'\.r\d+\.html$',p.name)}
        if current-old_news!=set(paths) or old_news-current:fail('new news set mismatch/deletion')
        if not set(revised)<=old_news:fail('revised article absent at baseline')
        tooling={x['path'] for x in features if x['feature']==TOOLING}
        for rel in files:
            if rel.startswith(('posts/','locales/ko/posts/')) and rel.removeprefix('locales/ko/') not in allowed:
                fail('article outside declared news scope '+rel)
            if rel.startswith('assets/images/') and not owns_image(rel):
                fail('image outside declared article folders '+rel)
            # 2026-11-27: every release file is an article file (a body or an image of a declared article), one of
            # the three list registers, or a tooling change the manifest declares (which the workflow review reads).
            body=rel.startswith(('posts/news/','locales/ko/posts/news/')) and rel.removeprefix('locales/ko/') in allowed
            if isinstance(rel,str) and not (body or owns_image(rel) or rel in REGISTERS or rel in tooling):
                fail('release file is not an article file, a list register or declared tooling '+rel)
        for url in allowed:
            for rel in [url,'locales/ko/'+url]:
                # 2026-11-27: a revised article may change only its images. Both bodies must still exist; only a NEW
                # article must also ship both bodies in this release.
                if not (root/rel).is_file() or (url not in revised and rel not in files):fail('missing paired release body '+rel)
            for rel in [url,'ko/'+url]:
                if not (site/rel).is_file():fail('missing built article '+rel)
        for url in revised:
            slug=Path(url).stem
            if not any(rel in (url,'locales/ko/'+url) or rel.startswith(('assets/images/news/'+slug+'/','assets/images/ko/news/'+slug+'/')) for rel in files):
                fail('revised article has no changed file '+url)
        # A revised article whose two bodies are both unchanged (an image-only revision) keeps its list rows and their
        # places exactly; only an article with a changed body may get a new row (title, summary, hashes).
        movable={u for u in revised if u in files or 'locales/ko/'+u in files}
        used={u:set() for u in revised}
        for lang,name,parse in [('en','assets/app.js',posts),('ko','locales/ko/posts.json',json.loads)]:
            source=git(root,'show',base+':'+name);current_text=(root/name).read_text(encoding='utf8')
            before=parse(source);after=parse(current_text)
            # F02: the posts array is the register; any other change of app.js is code and needs a tooling declaration
            if name=='assets/app.js' and name not in tooling and frame(source)!=frame(current_text):
                fail('assets/app.js changed outside the posts list without a tooling declaration')
            old={x['url']:x for x in before};new={x['url']:x for x in after}
            if len(new)!=len(after) or set(new)-set(old)!=set(paths) or set(old)-set(new):fail(lang+' metadata URL set mismatch')
            if not set(revised)<=set(old):fail(lang+' revised article missing from baseline metadata')
            if [x['url'] for x in before if x['url'] not in movable]!=[x['url'] for x in after if x['url'] not in movable and x['url'] not in paths]:
                fail(lang+' unrelated metadata ordering changed')
            # F05: an article revised without a body change stays at its own index (a body-revised row may not pass it)
            was=[x['url'] for x in before];now=[x['url'] for x in after]
            if any(u in was and u in now and was.index(u)!=now.index(u) for u in set(revised)-movable):
                fail(lang+' unrelated metadata ordering changed')
            if any(new.get(k)!=v for k,v in old.items() if k not in movable):fail(lang+' existing metadata modified')
            for u in revised:used[u]|=row_images(new.get(u))
        for url in revised:  # a file ADDED to a revised article's image folders must be used by the article (F04:
            slug=Path(url).stem  # exact path match against real image URLs of the built pages and the list rows)
            for rel in [url,'ko/'+url]:
                if (site/rel).is_file():used[url]|=page_images(rel,(site/rel).read_text(encoding='utf8',errors='replace'))
            for rel in files:
                if rel not in old_paths and rel.startswith(('assets/images/news/'+slug+'/','assets/images/ko/news/'+slug+'/')) and rel not in used[url]:
                    fail('added image of a revised article is not referenced by its built pages or list entry '+rel)
        old_assets=json.loads(git(root,'show',base+':locales/ko/assets.json'));new_assets=json.loads((root/'locales/ko/assets.json').read_text(encoding='utf8'))
        for rel in set(old_assets)|set(new_assets):
            if old_assets.get(rel)!=new_assets.get(rel) and not (owns_image(rel) and rel.startswith('assets/images/ko/news/') and rel in files and rel in new_assets):
                fail('asset binding outside changed article files '+rel)
        for rel in files:
            if rel.startswith('assets/images/ko/') and new_assets.get(rel)!=digest(root/rel):fail('new Korean asset is not bound '+rel)
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        fail('baseline/metadata validation error: '+str(exc))
    for rel,expected in files.items():
        if not isinstance(rel,str) or '\\' in rel or '..' in PurePosixPath(rel).parts or PurePosixPath(rel).is_absolute():fail('unsafe release path');continue
        path=root/rel
        if not rel.startswith(('posts/news/','assets/','locales/ko/','tools/','.github/workflows/','docs/','policies/')):fail('disallowed release path '+rel);continue
        if re.search(r'(^|/)(qa|data|local-source-archive|sources|prompts|publish)(/|$)|(?:v_final|v1_draft|fact_sheet|context|image_plan|authorization|receipt)\.(?:json|md)|_base\.(?:png|webp)|_layer\.html',rel):fail('private/source artifact '+rel)
        # 2026-11-27: an image folder holds raster images only (no .html page, no .svg: both can carry script)
        if rel.startswith(('posts/','locales/ko/posts/')) and path.suffix!='.html':fail('unexpected public file type '+rel)
        if rel.startswith('assets/images/') and path.suffix not in IMAGE_TYPES:fail('unexpected public file type '+rel)
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(root) or any(p.is_symlink() for p in path.parents if p!=root and p.is_relative_to(root)):fail('unsafe linked release path '+rel)
            if not isinstance(expected,str) or not re.fullmatch('[0-9a-f]{64}',expected) or digest(path)!=expected:fail('missing/stale release digest '+rel)
        except OSError:fail('missing release file '+rel)
    if require_proof:
        proof=manifest.get('verification',{})
        for key in ['content_review_sha256','local_publish_gate_sha256']:
            if not re.fullmatch('[0-9a-f]{64}',str(proof.get(key,''))):fail('missing actual local verification '+key)
    return errors
