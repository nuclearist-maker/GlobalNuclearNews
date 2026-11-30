import json,subprocess,tempfile,unittest,copy
from pathlib import Path
from news_deployment_scope import scope_errors,digest,site_path,page_images,row_images,FEATURES,REVISED_REASONS,REVISION_FEATURE,REVISION_REASONS,TOOLING,TOOLING_REASONS

class NewsScopeTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.site=self.root/'_site'
  def g(*args):return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.PIPE).decode().strip()
  self.g=g;g('init');g('config','user.name','Fixture');g('config','user.email','fixture@example.invalid')
  self.old='posts/news/2026-11-19-old.html';self.new='posts/news/2026-11-20-new.html'
  self.put(self.old,'old');self.put('locales/ko/'+self.old,'old-ko')
  self.put('assets/app.js','const posts = '+json.dumps([{'url':self.old,'title':'old'}])+';')
  self.put('locales/ko/posts.json',json.dumps([{'url':self.old,'title':'old-ko'}]));self.put('locales/ko/assets.json','{}')
  g('add','.');g('commit','-qm','baseline');base=g('rev-parse','HEAD')
  self.put(self.new,'new');self.put('locales/ko/'+self.new,'new-ko');self.put('_site/'+self.new,'new');self.put('_site/ko/'+self.new,'new-ko')
  self.put('assets/app.js','const posts = '+json.dumps([{'url':self.old,'title':'old'},{'url':self.new,'title':'new'}])+';')
  self.put('locales/ko/posts.json',json.dumps([{'url':self.old,'title':'old-ko'},{'url':self.new,'title':'new-ko'}]))
  names=[self.new,'locales/ko/'+self.new,'assets/app.js','locales/ko/posts.json']
  self.m={'kind':'news-publication','new_posts':[],'base_commit':base,'new_news_paths':[self.new],'release_files':{x:digest(self.root/x) for x in names},'changed_features':[{'path':x,'feature':FEATURES[x][0],'reason':FEATURES[x][1].format(n=1)} for x in names[-2:]],'verification':{'content_review_sha256':'1'*64,'local_publish_gate_sha256':'2'*64}}
 def put(self,p,text):
  target=self.root/p;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text,encoding='utf8')
 def errors(self):return scope_errors(self.m,self.root,self.site)
 def test_valid(self):self.assertEqual([],self.errors())
 def test_missing_counterpart(self):
  (self.root/'locales/ko'/self.new).unlink();self.assertTrue(self.errors())
 def test_undeclared_file(self):
  self.put('assets/leak.txt','internal');self.assertTrue(self.errors())
 def test_stale_hash(self):
  self.put(self.new,'changed');self.assertTrue(self.errors())
 def test_missing_metadata_prefix(self):
  self.put('assets/app.js','invalid metadata');self.assertTrue(self.errors())
 def test_metadata_edit_even_if_declared(self):
  self.put('locales/ko/posts.json',json.dumps([{'url':self.old,'title':'changed'},{'url':self.new,'title':'new-ko'}]));self.m['release_files']['locales/ko/posts.json']=digest(self.root/'locales/ko/posts.json');self.assertTrue(self.errors())
 def test_old_body_change(self):
  self.put(self.old,'changed');self.assertTrue(self.errors())
 def test_deletion(self):
  (self.root/self.old).unlink();self.assertTrue(self.errors())
 def test_no_proof(self):
  self.m['verification']={};self.assertTrue(self.errors())
 def test_bad_path(self):
  self.m['release_files']['../escape']='a'*64;self.assertTrue(self.errors())
 def test_private_source(self):
  p='assets/images/news/context.json';self.put(p,'{}');self.m['release_files'][p]=digest(self.root/p);self.assertTrue(self.errors())
 def test_reserved_kind(self):
  self.m['kind']='pe-board';self.assertTrue(self.errors())
 def test_missing_built_page(self):
  (self.site/'ko'/self.new).unlink();self.assertTrue(self.errors())
 def test_duplicate_paths(self):
  self.m['new_news_paths']*=2;self.assertTrue(self.errors())
 def test_coordinator_manifest_only(self):
  self.put('qa/deployments/publication.json','{}');self.put('qa/deployments/other.json','{}');self.g('add','qa');self.g('commit','-qm','coordinator')
  self.m['base_commit']=self.g('rev-parse','HEAD');self.put('qa/deployments/publication.json','{"v":2}');self.assertEqual([],self.errors())
  self.put('qa/deployments/other.json','{"v":2}');self.assertTrue(self.errors())

 def test_new_post_still_needs_both_bodies(self):
  # the Korean body exists in the repository but is not a release file: a NEW article must ship both bodies
  del self.m['release_files']['locales/ko/'+self.new]
  self.assertTrue(any('missing paired release body' in e for e in self.errors()))
 # 2026-11-27 attack test S05: every release file is an article file, a list register or declared tooling
 def add(self,p,text='x'):
  self.put(p,text);self.m['release_files'][p]=digest(self.root/p)
 def test_new_post_image_is_an_article_file(self):
  self.add('assets/images/news/2026-11-20-new/body_01.webp');self.assertEqual([],self.errors())
 def test_new_post_stray_new_file(self):
  for p in ('assets/evil.js','locales/ko/notes.json','assets/extra.css'):
   self.add(p);self.assertTrue(any('not an article file, a list register or declared tooling '+p in e for e in self.errors()),p)
 def test_new_post_declared_tooling_file(self):
  self.add('tools/helper.py');self.assertTrue(any('not an article file' in e for e in self.errors()))
  self.m['changed_features'].append({'path':'tools/helper.py','feature':'Some other feature','reason':TOOLING_REASONS[1]})
  self.assertTrue(any('not an article file' in e for e in self.errors()))
  self.m['changed_features'][-1]['feature']='Reviewed publication tooling change';self.assertEqual([],self.errors())
 def test_new_post_image_folder_takes_raster_images_only(self):
  for name in ('page.html','figure.svg','data.json','body_01.WEBP'):
   p='assets/images/news/2026-11-20-new/'+name;self.add(p)
   self.assertTrue(any('unexpected public file type '+p in e for e in self.errors()),p)
   del self.m['release_files'][p];(self.root/p).unlink()

class RevisionScopeTests(unittest.TestCase):
 """2026-11-27: revision of published articles (revised_news_paths), including an image-only revision."""
 A='2026-11-19-alpha';B='2026-11-19-beta'
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.site=self.root/'_site'
  def g(*args):return subprocess.check_output(['git','-C',str(self.root),*args],stderr=subprocess.PIPE).decode().strip()
  self.g=g;g('init');g('config','user.name','Fixture');g('config','user.email','fixture@example.invalid')
  assets={}
  for s in (self.A,self.B):
   url=self.url(s);self.put(url,'en '+s);self.put('locales/ko/'+url,'ko '+s);self.put('_site/'+url,'en '+s);self.put('_site/ko/'+url,'ko '+s)
   self.put(self.en(s),'webp '+s);self.put(self.ko(s),'avif '+s);assets[self.ko(s)]=digest(self.root/self.ko(s))
  self.rows=lambda t:[{'url':self.url(s),'title':t+s} for s in (self.A,self.B)]
  self.put('assets/app.js','const posts = '+json.dumps(self.rows('en'))+';')
  self.put('locales/ko/posts.json',json.dumps(self.rows('ko')));self.put('locales/ko/assets.json',json.dumps(assets))
  g('add','assets','locales','posts');g('commit','-qm','baseline');self.base=g('rev-parse','HEAD');self.assets=assets
  # image-only revision of A: both images replaced at the same paths, the Korean hash list updated
  self.put(self.en(self.A),'webp v2');self.put(self.ko(self.A),'avif v2');self.bind()
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json'])
 def url(self,s):return 'posts/news/'+s+'.html'
 def en(self,s):return 'assets/images/news/'+s+'/body_01.webp'
 def ko(self,s):return 'assets/images/ko/news/'+s+'/body_01.avif'
 def put(self,p,text):
  target=self.root/p;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text,encoding='utf8')
 def bind(self):
  for rel in list(self.assets):
   if (self.root/rel).is_file():self.assets[rel]=digest(self.root/rel)
  self.put('locales/ko/assets.json',json.dumps(self.assets))
 def manifest(self,revised,names):
  self.m={'kind':'news-publication','new_posts':[],'base_commit':self.base,'new_news_paths':[],'revised_news_paths':sorted(self.url(s) for s in revised),
   'release_files':{x:digest(self.root/x) for x in names},'changed_features':[self.feature(x,len(revised)) for x in names],
   'verification':{'content_review_sha256':'1'*64,'local_publish_gate_sha256':'2'*64}}
 def feature(self,x,n):
  # the fixed public texts (F01): a register gets its revision sentence, every other path the revision feature
  if x in REVISED_REASONS:return {'path':x,'feature':FEATURES[x][0],'reason':REVISED_REASONS[x].format(n=n)}
  return {'path':x,'feature':REVISION_FEATURE,'reason':REVISION_REASONS[0]}
 def errors(self):return scope_errors(self.m,self.root,self.site)
 def has(self,text):return any(text in e for e in self.errors())
 def test_revision_image_only(self):self.assertEqual([],self.errors())
 def rebuild(self,s):
  # 2026-11-29 (workflow review F01): a changed body comes with its rebuilt pages. This fixture's "build" is a copy.
  # scope_errors itself only needs the built pages to exist; that they are the render of the current bodies is
  # judged by the release gate (scripts/check_daily_news_release.py source_render_errors, rule G-RENDER).
  for src,page in ((self.url(s),'_site/'+self.url(s)),('locales/ko/'+self.url(s),'_site/ko/'+self.url(s))):
   self.put(page,(self.root/src).read_text(encoding='utf8'))
 def test_revision_body_and_images(self):
  self.put(self.url(self.A),'en v2');self.put('locales/ko/'+self.url(self.A),'ko v2');self.rebuild(self.A)
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json',self.url(self.A),'locales/ko/'+self.url(self.A)])
  self.assertEqual([],self.errors())
 def test_revision_one_language_body(self):
  # the relaxed rule also admits a revision that changes one body only (both bodies must still exist)
  self.put('locales/ko/'+self.url(self.A),'ko v2');self.rebuild(self.A)
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json','locales/ko/'+self.url(self.A)])
  self.assertEqual([],self.errors())
  self.assertEqual('ko v2',(self.site/'ko'/self.url(self.A)).read_text(encoding='utf8'))
 def test_revision_without_changed_file(self):
  self.manifest([self.A,self.B],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json'])
  self.assertTrue(self.has('revised article has no changed file '+self.url(self.B)))
 def test_revision_body_missing_at_root(self):
  (self.root/'locales/ko'/self.url(self.A)).unlink()
  self.assertTrue(self.has('missing paired release body locales/ko/'+self.url(self.A)))
 def test_revision_other_slug_image(self):
  self.put(self.en(self.B),'webp v2')
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json',self.en(self.B)])
  self.assertTrue(self.has('image outside declared article folders '+self.en(self.B)))
 def test_revision_undeclared_changed_file(self):
  self.put(self.en(self.B),'webp v2');self.assertTrue(self.has('changed-file coverage mismatch'))
 def test_revision_metadata_of_unrevised_post(self):
  rows=self.rows('ko');rows[1]['title']='changed';self.put('locales/ko/posts.json',json.dumps(rows))
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json','locales/ko/posts.json'])
  self.assertTrue(self.has('ko existing metadata modified'))
 def test_revision_removed_image(self):
  (self.root/self.en(self.A)).unlink();self.assertTrue(self.has('deletions are forbidden'))
 def test_revision_stale_asset_hash(self):
  self.put(self.ko(self.A),'avif v3');self.m['release_files'][self.ko(self.A)]=digest(self.root/self.ko(self.A))
  self.assertTrue(self.has('new Korean asset is not bound'))
 def test_revision_not_at_baseline(self):
  self.m['revised_news_paths']=sorted([self.url(self.A),'posts/news/2026-11-20-none.html'])
  self.assertTrue(self.has('revised article absent at baseline'))
 def test_revision_also_listed_as_new(self):
  self.m['new_news_paths']=[self.url(self.A)];self.assertTrue(self.has('news path groups empty or overlapping'))
 def test_revision_no_proof(self):
  self.m['verification']={};self.assertTrue(self.has('missing actual local verification'))
 # ---- 2026-11-27 attack tests (adv_scope.py S01-S05, S20)
 def extra(self,name,text='x'):
  p='assets/images/news/'+self.A+'/'+name;self.put(p,text);return p
 def test_revision_html_page_in_image_folder(self):
  p=self.extra('landing.html','<html><script>alert(1)</script></html>');self.manifest([self.A],[p])
  self.assertTrue(self.has('unexpected public file type '+p))
 def test_revision_svg_in_image_folder(self):
  p='assets/images/ko/news/'+self.A+'/x.svg';self.put(p,'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>')
  self.assets[p]=digest(self.root/p);self.put('locales/ko/assets.json',json.dumps(self.assets))
  self.manifest([self.A],[p,'locales/ko/assets.json']);self.assertTrue(self.has('unexpected public file type '+p))
 def test_revision_added_image_must_be_referenced(self):
  p=self.extra('body_02.webp');names=[self.en(self.A),self.ko(self.A),'locales/ko/assets.json',p]
  self.manifest([self.A],names);self.assertTrue(self.has('added image of a revised article is not referenced by its built pages or list entry '+p))
  self.put('_site/'+self.url(self.A),'<img src="../../'+p+'">');self.assertEqual([],self.errors())
 def test_revision_added_korean_image_referenced_by_korean_page(self):
  p='assets/images/ko/news/'+self.A+'/body_02.avif';self.put(p,'avif new');self.assets[p]=digest(self.root/p);self.bind()
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json',p]);self.assertTrue(self.has('is not referenced'))
  self.put('_site/ko/'+self.url(self.A),'<img src="/GlobalNuclearNews/'+p+'">');self.assertEqual([],self.errors())
 def test_revision_add_only(self):
  # R-07: adding an image to a published article is a revision (no existing file changed)
  p=self.extra('body_02.webp');self.put('_site/'+self.url(self.A),'<img src="../../'+p+'">')
  self.g('checkout','-q','--',self.en(self.A),self.ko(self.A),'locales/ko/assets.json')
  self.manifest([self.A],[p]);self.assertEqual([],self.errors())
 def test_revision_unchanged_bodies_keep_the_list_row(self):
  rows=self.rows('en');rows[0]['title']='COMPLETELY DIFFERENT TITLE';self.put('assets/app.js','const posts = '+json.dumps(rows)+';')
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json','assets/app.js'])
  self.assertTrue(self.has('en existing metadata modified'))
 def test_revision_unchanged_bodies_keep_the_row_position(self):
  for name,lang,dump in (('assets/app.js','en',lambda r:'const posts = '+json.dumps(r)+';'),('locales/ko/posts.json','ko',json.dumps)):
   self.put(name,dump(self.rows(lang)[::-1]))
   self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json',name])
   self.assertTrue(self.has(lang+' unrelated metadata ordering changed'),name)
   self.put(name,dump(self.rows(lang)))
 def test_revision_changed_body_may_change_its_row(self):
  self.put(self.url(self.A),'en v2');self.rebuild(self.A);rows=self.rows('en');rows[0]['title']='new title'
  self.put('assets/app.js','const posts = '+json.dumps(rows[::-1])+';')
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json','assets/app.js',self.url(self.A)])
  self.assertEqual([],self.errors())
 def test_revision_stray_new_files(self):
  names=[self.en(self.A),self.ko(self.A),'locales/ko/assets.json']
  for p in ('assets/evil.js','locales/ko/notes.json'):
   self.put(p,'x');self.manifest([self.A],names+[p])
   self.assertTrue(self.has('release file is not an article file, a list register or declared tooling '+p),p)
   (self.root/p).unlink()
 def test_revision_declared_tooling(self):
  names=[self.en(self.A),self.ko(self.A),'locales/ko/assets.json','tools/rule.py'];self.put('tools/rule.py','x=1')
  self.manifest([self.A],names);self.assertTrue(self.has('not an article file'))
  self.m['changed_features'][-1].update(feature=TOOLING,reason=TOOLING_REASONS[0]);self.assertEqual([],self.errors())
 def test_mixed_new_and_revised(self):
  u='posts/news/2026-11-20-new.html'
  for p in (u,'locales/ko/'+u,'_site/'+u,'_site/ko/'+u):self.put(p,'n')
  self.put('assets/app.js','const posts = '+json.dumps(self.rows('en')+[{'url':u,'title':'n'}])+';')
  self.put('locales/ko/posts.json',json.dumps(self.rows('ko')+[{'url':u,'title':'n'}]))
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json',u,'locales/ko/'+u,'assets/app.js','locales/ko/posts.json'])
  self.m['new_news_paths']=[u];self.assertTrue(self.has('one release holds new articles or revised articles, not both'))
 def test_non_ascii_file_name_is_seen(self):
  self.put('assets/images/news/'+self.B+'/그림.webp','x');self.assertTrue(self.has('changed-file coverage mismatch'))
  self.assertTrue(self.has('그림.webp'))

 # ---- 2026-11-27 Codex tool review F01, F02, F04, F05
 def test_private_reason_in_a_valid_manifest_is_refused(self):
  self.assertEqual([],self.errors())
  good=copy.deepcopy(self.m['changed_features'])
  for i in range(len(good)):
   for key,value in (('reason','사용자 승인: 그림 2를 고쳐 주세요'),('reason','blog/news/posts/x/review/resolution.json'),
                     ('reason','The user approved this by mail; go ahead'),('feature','Approved by the user')):
    self.m['changed_features']=copy.deepcopy(good);self.m['changed_features'][i][key]=value
    self.assertTrue(self.has('changed feature is not a fixed public text for '+good[i]['path']),(i,key,value))
 def test_register_reason_must_state_the_right_count_and_kind(self):
  i=next(k for k,x in enumerate(self.m['changed_features']) if x['path']=='locales/ko/assets.json')
  for bad in (REVISED_REASONS['locales/ko/assets.json'].format(n=2),FEATURES['locales/ko/assets.json'][1].format(n=1)):
   self.m['changed_features'][i]['reason']=bad;self.assertTrue(self.has('changed feature is not a fixed public text'),bad)
 def test_tooling_reason_is_a_fixed_text(self):
  names=[self.en(self.A),self.ko(self.A),'locales/ko/assets.json','tools/rule.py'];self.put('tools/rule.py','x=1')
  for reason,ok in ((TOOLING_REASONS[0],True),(TOOLING_REASONS[1],True),('reviewed helper change',False),('사용자 승인',False)):
   self.manifest([self.A],names);self.m['changed_features'][-1].update(feature=TOOLING,reason=reason)
   self.assertEqual(ok,not self.errors(),reason)
 def app(self,head='',tail=';',rows=None):
  self.put('assets/app.js',head+'const posts = '+json.dumps(rows or self.rows('en'))+tail)
 def test_app_js_code_change_needs_a_tooling_declaration(self):
  names=[self.en(self.A),self.ko(self.A),'locales/ko/assets.json','assets/app.js']
  for head,tail in (('fetch("//x");\n',';'),('',';\nfetch("//x");'),('',' ;')):
   self.app(head,tail);self.manifest([self.A],names)  # declared as an ordinary list update
   self.assertTrue(self.has('assets/app.js changed outside the posts list without a tooling declaration'),(head,tail))
   i=next(k for k,x in enumerate(self.m['changed_features']) if x['path']=='assets/app.js')
   self.m['changed_features'][i].update(feature=TOOLING,reason=TOOLING_REASONS[1]);self.assertEqual([],self.errors(),(head,tail))
 def test_app_js_list_only_change_needs_no_tooling(self):
  self.put(self.url(self.A),'en v2');self.rebuild(self.A);rows=self.rows('en');rows[0]['title']='new title';self.app(rows=rows)
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json','assets/app.js',self.url(self.A)])
  self.assertEqual([],self.errors())
 def added(self,page):
  p=self.extra('body_02.webp');self.put('_site/'+self.url(self.A),page)
  self.manifest([self.A],[self.en(self.A),self.ko(self.A),'locales/ko/assets.json',p]);return p
 def test_added_image_reference_is_an_exact_image_url(self):
  base='assets/images/news/'+self.A+'/'
  refused=['<img src="../../'+base+'body_02.webp.avif">',                 # another file whose name starts the same
           '<!-- <img src="../../'+base+'body_02.webp"> -->',            # a comment
           '<p>../../'+base+'body_02.webp</p>',                           # plain text
           '<a href="../../'+base+'body_02.webp">link</a>',               # not an image attribute
           '<img alt="../../'+base+'body_02.webp" src="../../'+base+'body_01.webp">',
           '<img src="https://example.org/GlobalNuclearNews/'+base+'body_02.webp">',   # another host
           '<img src="../../'+base+'sub/body_02.webp">',
           '<link rel="stylesheet" as="image" href="../../'+base+'body_02.webp">',   # workflow re-review F02: not an image preload
           '<meta name="twitter:image" content="../../'+base+'body_02.webp">',
           '<img data-src="../../'+base+'body_02.webp" src="../../'+base+'body_01.webp">',
           # 2026-11-27 workflow review F01: same host but outside the site prefix /GlobalNuclearNews/
           '<img src="/'+base+'body_02.webp">',                                        # root-absolute path
           '<img src="https://nuclearist-maker.github.io/'+base+'body_02.webp">',      # same host, no prefix
           '<img src="//nuclearist-maker.github.io/'+base+'body_02.webp">',
           '<img src="../../../'+base+'body_02.webp">',                                # climbs above the prefix
           '<img src="/GlobalNuclearNewsX/'+base+'body_02.webp">',
           '<img src="ftp://nuclearist-maker.github.io/GlobalNuclearNews/'+base+'body_02.webp">']
  for page in refused:
   self.added(page);self.assertTrue(self.has('is not referenced by its built pages or list entry '+base+'body_02.webp'),page)
  accepted=['<img src="../../'+base+'body_02.webp">',
            '<img src="/GlobalNuclearNews/'+base+'body_02.webp?v=3#top">',
            '<img src="https://nuclearist-maker.github.io/GlobalNuclearNews/'+base.replace('-','%2D')+'body%5F02.webp">',   # percent-encoded
            '<picture><source media="(max-width: 600px)" srcset="../../'+base+'body_02.webp 1x, ../../'+base+'x.webp 2x"><img src="../../'+base+'body_01.webp"></picture>',
            '<meta property="og:image" content="https://nuclearist-maker.github.io/GlobalNuclearNews/'+base+'body_02.webp">',
            '<IMG SRC=\'../../'+base+'body_02.webp\'/>',
            '<img src="//nuclearist-maker.github.io/GlobalNuclearNews/'+base+'body_02.webp">',
            '<link rel="preload" as="image" href="../../'+base+'body_02.webp">',
            '<img src="/%47lobalNuclearNews/'+base+'body_02.webp">']
  for page in accepted:
   self.added(page);self.assertEqual([],self.errors(),page)
 def test_added_image_referenced_by_the_list_row_thumbnail(self):
  # a body-revised article may get a new row; its thumbnail field is an image reference, its alt text is not
  p=self.extra('thumbnail_02.webp');self.put(self.url(self.A),'en v2');self.rebuild(self.A);rows=self.rows('en')
  names=[self.en(self.A),self.ko(self.A),'locales/ko/assets.json','assets/app.js',self.url(self.A),p]
  rows[0]['thumbnailAlt']=p;rows[0]['imageNote']=p;rows[0]['image']=p
  self.app(rows=rows);self.manifest([self.A],names);self.assertTrue(self.has('is not referenced'))  # not the schema's image field
  rows[0]['thumbnail']=p;self.app(rows=rows);self.manifest([self.A],names);self.assertEqual([],self.errors())
 def test_image_only_revision_keeps_its_index_when_another_revision_moves(self):
  # A: image-only revision. B: body revision (its row may change). [A, B] -> [B, A] moves A although its row is equal
  self.put(self.url(self.B),'en v2 beta');self.rebuild(self.B);names=[self.en(self.A),self.ko(self.A),'locales/ko/assets.json',self.url(self.B)]
  for name,lang in (('assets/app.js','en'),('locales/ko/posts.json','ko')):
   rows=self.rows(lang)
   self.put(name,('const posts = '+json.dumps(rows[::-1])+';') if lang=='en' else json.dumps(rows[::-1]))
   self.manifest([self.A,self.B],names+[name]);self.assertTrue(self.has(lang+' unrelated metadata ordering changed'),name)
   self.put(name,('const posts = '+json.dumps(rows)+';') if lang=='en' else json.dumps(rows))
  self.manifest([self.A,self.B],names);self.assertEqual([],self.errors())

class ReferenceUrlTests(unittest.TestCase):
 """2026-11-27 workflow review F01: a URL is a repository path only inside the site prefix /GlobalNuclearNews/."""
 EN='posts/news/2026-11-27-post.html';KO='ko/posts/news/2026-11-27-post.html'
 E='assets/images/news/2026-11-27-post/body_02.webp';K='assets/images/ko/news/2026-11-27-post/body_02.avif'
 def test_forms_our_pages_use(self):
  # English article: relative to posts/news/. Korean article and list: site-absolute. English list: relative to the root.
  self.assertEqual(site_path(self.EN,'../../'+self.E),self.E)
  self.assertEqual(site_path(self.KO,'/GlobalNuclearNews/'+self.K),self.K)
  self.assertEqual(site_path('index.html',self.E),self.E)
  self.assertEqual(site_path(self.EN,'https://nuclearist-maker.github.io/GlobalNuclearNews/'+self.E+'?v=2#x'),self.E)
  self.assertEqual(row_images({'thumbnail':self.E,'thumbnailAlt':self.K,'title':self.E}),{self.E})
  self.assertEqual(row_images({'thumbnail':'/GlobalNuclearNews/'+self.K}),{self.K})
  page='<article><figure class="article-image"><img alt="a" loading="lazy" src="/GlobalNuclearNews/'+self.K+'"/></figure></article>'
  self.assertEqual(page_images(self.KO,page),{self.K})
  page='<img alt="a" height="900" src="../../'+self.E+'" width="1600"/>'
  self.assertEqual(page_images(self.EN,page),{self.E})
 def test_outside_the_site_prefix_is_not_a_repository_path(self):
  for page,value in ((self.EN,'/'+self.E),(self.KO,'/'+self.K),(self.EN,'https://nuclearist-maker.github.io/'+self.E),
                     (self.EN,'//nuclearist-maker.github.io/'+self.E),(self.EN,'../../../'+self.E),(self.KO,'../../../../'+self.K),
                     (self.EN,'/GlobalNuclearNewsX/'+self.E),(self.EN,'/globalnuclearnews/'+self.E),
                     (self.EN,'https://example.org/GlobalNuclearNews/'+self.E),(self.EN,'data:image/png;base64,AAAA'),
                     (self.EN,'file:///GlobalNuclearNews/'+self.E),('index.html','/'+self.E)):
   self.assertIsNone(site_path(page,value),(page,value))
  self.assertEqual(row_images({'thumbnail':'/'+self.E}),set())
  self.assertEqual(page_images(self.EN,'<img src="/'+self.E+'"><img srcset="/'+self.E+' 1x">'),set())

class ReferenceFormTests(unittest.TestCase):
 """2026-11-27 workflow re-review F02: only the image forms our pages and list rows really have are references."""
 EN='posts/news/2026-11-27-post.html';E='assets/images/news/2026-11-27-post/body_02.webp'
 def found(self,html):return page_images(self.EN,html)
 def test_link_is_an_image_reference_only_as_an_image_preload(self):
  u='../../'+self.E
  for html in ('<link rel="stylesheet" as="image" href="'+u+'">','<link rel="stylesheet" href="'+u+'">','<link rel="image_src" href="'+u+'">',
               '<link rel="preload" as="style" href="'+u+'">','<link rel="preload" href="'+u+'">','<link rel="icon" type="image/png" href="'+u+'">',
               '<link rel="preload stylesheet" as="image" href="'+u+'">','<link rel="prefetch" as="image" href="'+u+'">',
               '<link rel="preload" as="image" imagesrcset="'+u+' 1x">','<link as="image" href="'+u+'">'):
   self.assertEqual(self.found(html),set(),html)
  for html in ('<link rel="preload" as="image" href="'+u+'">','<LINK REL="Preload" AS="IMAGE" HREF="'+u+'"/>'):
   self.assertEqual(self.found(html),{self.E},html)
 def test_only_img_source_and_og_image_attributes(self):
  u='../../'+self.E
  for html in ('<img data-src="'+u+'">','<img data-srcset="'+u+' 1x">','<source data-srcset="'+u+'">','<video poster="'+u+'"></video>',
               '<meta name="twitter:image" content="'+u+'">','<meta property="og:image:alt" content="'+u+'">','<meta property="og:url" content="'+u+'">',
               '<meta name="description" content="'+u+'">','<object data="'+u+'"></object>','<div style="background:url('+u+')"></div>',
               '<script type="application/ld+json">{"image":"'+u+'"}</script>','<input type="image" src="'+u+'">'):
   self.assertEqual(self.found(html),set(),html)
  for html in ('<img src="'+u+'">','<picture><source srcset="'+u+' 1x"><img src="x.webp"></picture>','<meta property="og:image" content="'+u+'">',
               '<meta name="og:image" content="'+u+'">'):
   self.assertIn(self.E,self.found(html),html)
 def test_list_row_image_field_is_thumbnail_only(self):
  for key in ('imageNote','image','thumbnailAlt','thumbnailCredit','thumbnail2','ogImage','Thumbnail','thumbnail_url','title','url'):
   self.assertEqual(row_images({key:self.E}),set(),key)
  self.assertEqual(row_images({'thumbnail':self.E,'imageNote':'assets/images/news/2026-11-27-post/other.webp'}),{self.E})
  for row in (None,[],'x',{'thumbnail':None},{'thumbnail':3},{'thumbnail':['a']}):
   self.assertEqual(row_images(row),set(),repr(row))

if __name__=='__main__':unittest.main()
