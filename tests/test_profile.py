import importlib.util, pathlib, tempfile, unittest, json, urllib.error
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('profile_assets', pathlib.Path(__file__).parents[1]/'scripts/profile.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


class SnapshotProtection(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.temp.name)
        self.dest = self.root/'assets/anilist'
        self.dest.mkdir(parents=True)
        self.good = p.card(100,100,'Saved',p.text(10,40,'Saved'))
        (self.dest/'a.svg').write_text(self.good)

    def tearDown(self): self.temp.cleanup()

    def test_one_bad_card_preserves_entire_module(self):
        with self.assertRaises(ValueError):
            p.promote('anilist',{'a.svg':p.card(100,100,'New',p.text(10,40,'New')),
                                'b.svg':p.card(100,100,'API error: 401','')},root=self.root)
        self.assertEqual((self.dest/'a.svg').read_text(),self.good)
        self.assertFalse((self.dest/'b.svg').exists())

    def test_malformed_xml_does_not_overwrite_saved_card(self):
        with self.assertRaises(Exception):p.promote('anilist',{'a.svg':'<svg>'},root=self.root)
        self.assertEqual((self.dest/'a.svg').read_text(),self.good)

    def test_healthy_module_replaces_old_snapshot(self):
        new = p.card(100,100,'New',p.text(10,40,'New'))
        p.promote('anilist',{'a.svg':new,'data.json':'{"date":"2026-09-14"}'},root=self.root)
        self.assertEqual((self.dest/'a.svg').read_text(),new)

    def test_shorter_healthy_list_removes_only_generated_thumbnails(self):
        (self.dest/'character-9.light.svg').write_text(self.good)
        p.promote('anilist', {'character-0.light.svg':self.good, 'data.json':'{}'}, root=self.root)
        self.assertFalse((self.dest/'character-9.light.svg').exists())
        self.assertTrue((self.dest/'a.svg').exists())

    def test_github_promote_removes_obsolete_repo_cards(self):
        gh_dest = self.root/'assets/github'
        gh_dest.mkdir(parents=True)
        (gh_dest/'OldRepo.light.svg').write_text(self.good)
        p.promote('github', {'NewRepo.light.svg':self.good, 'data.json':'{}'}, root=self.root)
        self.assertFalse((gh_dest/'OldRepo.light.svg').exists())
        self.assertTrue((gh_dest/'NewRepo.light.svg').exists())

    def test_design_promote_removes_obsolete_assets(self):
        d_dest = self.root/'assets/design'
        d_dest.mkdir(parents=True)
        (d_dest/'trakt.light.svg').write_text(self.good)
        p.promote('design', {'hero.light.svg':self.good}, root=self.root)
        self.assertFalse((d_dest/'trakt.light.svg').exists())
        self.assertTrue((d_dest/'hero.light.svg').exists())

    def test_external_image_is_rejected(self):
        with self.assertRaises(ValueError):
            p.validate_svg(p.card(100,100,'A','<image href="https://example.com/img.png"/>'))

    def test_markup_in_title_is_escaped(self):
        label='A & B <script>alert(1)</script>'
        root=p.validate_svg(p.card(300,100,label,p.text(10,40,label)))
        self.assertEqual(root.find(p.NS+'title').text,label)
        self.assertFalse(list(root.iter(p.NS+'script')))

    def test_path_traversal_is_rejected(self):
        with self.assertRaises(ValueError):p.promote('anilist',{'../../bad.svg':self.good},root=self.root)

    def test_graphql_errors_in_http_200_never_publish(self):
        with patch.object(p,'json_request',return_value={'data':{'User':None},'errors':[{'message':'Not Found'}]}),patch.object(p,'promote') as publish:
            with self.assertRaises(p.SourceError):p.anilist()
            publish.assert_not_called()

    def test_recent_lists_include_completed_entries_and_sort_by_update(self):
        def entry(ident, updated, status):
            return {'progress': 3, 'updatedAt': updated, 'status': status, 'media': {
                'id': ident, 'title': {'native': str(ident)},
                'coverImage': {'large': 'https://example.com/cover.png'}, 'siteUrl': 'https://anilist.co/anime/'+str(ident)}}
        response = {'data': {'User': {'id': p.CONFIG['anilist_id'], 'name': 'Duke486',
                    'favourites': {'characters': {'nodes': []}}},
                    'reading': {'mediaList': [entry(1, 10, 'CURRENT'), entry(2, 30, 'COMPLETED')]},
                    'watching': {'mediaList': [entry(3, 20, 'PAUSED'), entry(4, 40, 'COMPLETED')]}}}
        with patch.object(p, 'json_request', return_value=response) as request, patch.object(p, 'image_uri', return_value='data:image/png;base64,AA=='), patch.object(p, 'promote') as publish:
            p.anilist()
        payload = request.call_args.args[1]
        self.assertNotIn('status: CURRENT', payload['query'])
        self.assertIn('type: ANIME, sort: UPDATED_TIME_DESC', payload['query'])
        self.assertIn('type: MANGA, sort: UPDATED_TIME_DESC', payload['query'])
        files = publish.call_args.args[1]
        data = json.loads(files['data.json'])
        self.assertEqual([e['media']['id'] for e in data['reading']], [2, 1])
        self.assertEqual([e['media']['id'] for e in data['watching']], [4, 3])
        self.assertIn('watching-0.dark.svg', files)
        self.assertEqual(set(data['reading'][0]), {'media'})
        self.assertNotIn('chapters', payload['query'])
        self.assertNotIn('episodes', payload['query'])
        self.assertNotIn('progress', payload['query'])
        self.assertNotIn('已读', files['reading-0.light.svg'])
        self.assertNotIn('已看', files['watching-0.light.svg'])
        self.assertFalse(any(name.startswith('favorite-') for name in files))

    def test_missing_recent_list_preserves_snapshot(self):
        response = {'data': {'User': {'id': p.CONFIG['anilist_id']}, 'reading': {'mediaList': None}}}
        with patch.object(p, 'json_request', return_value=response), patch.object(p, 'promote') as publish:
            with self.assertRaises(p.SourceError): p.anilist()
        publish.assert_not_called()

    def test_http_error_never_discloses_query_key(self):
        secret='FAKE_TEST_SECRET'
        error=urllib.error.HTTPError('https://example.com/?key='+secret,401,'unauthorized',{},None)
        with patch.object(p.urllib.request,'urlopen',side_effect=error):
            with self.assertRaises(p.SourceError) as caught:p.request('https://example.com/?key='+secret)
        self.assertEqual(str(caught.exception),'HTTP 401')
        self.assertNotIn(secret,str(caught.exception))

    def test_rate_limit_has_bounded_retry_and_preserves_card(self):
        error=urllib.error.HTTPError('https://example.com',429,'limited',{'Retry-After':'300'},None)
        with patch.object(p.urllib.request,'urlopen',side_effect=error) as urlopen,patch.object(p.time,'sleep') as sleep:
            with self.assertRaises(p.SourceError):p.request('https://example.com')
        self.assertEqual(urlopen.call_count,3)
        self.assertEqual(sleep.call_count,2)
        self.assertTrue(all(call.args[0] <= 15 for call in sleep.call_args_list))
        self.assertEqual((self.dest/'a.svg').read_text(),self.good)

    def test_timeout_is_bounded(self):
        with patch.object(p.urllib.request,'urlopen',side_effect=TimeoutError),patch.object(p.time,'sleep'):
            with self.assertRaises(p.SourceError):p.request('https://example.com')

    def test_readme_images_use_direct_raw_urls_and_content_keys(self):
        folder=self.root/'assets/design';folder.mkdir(parents=True)
        for theme in ('light','dark'):(folder/f'hero.{theme}.svg').write_text(self.good)
        with patch.object(p,'ASSETS',self.root/'assets'):
            first=p.image_md('design/hero','Title',800)
            (folder/'hero.light.svg').write_text(self.good+'\n')
            second=p.image_md('design/hero','Title',800)
        self.assertIn('https://raw.githubusercontent.com/Duke486/Duke486/main/assets/design/hero.light.svg?v=',first)
        self.assertNotEqual(first,second)
        self.assertNotIn(' height=', first)

    def test_interest_assets_keep_compact_footprints(self):
        paths = list((p.ASSETS/'anilist').glob('*.svg'))
        self.assertGreaterEqual(len(paths), 32)
        for path in paths:
            root = p.ET.parse(path).getroot()
            width, height = (84, 132) if path.name.startswith('character-') else (128, 148)
            self.assertEqual((root.get('width'), root.get('height')), (str(width), str(height)), path.name)
            if width == 84:
                portrait = root.find('.//'+p.NS+'image')
                self.assertEqual(portrait.get('preserveAspectRatio'), 'xMidYMid meet')
                self.assertGreater(float(portrait.get('height')), float(portrait.get('width')))
            with patch.object(p, 'ASSETS', p.ASSETS):
                markup = p.image_md(str(path.relative_to(p.ASSETS)).rsplit('.', 2)[0], 'test', width)
            self.assertIn(f'width="{width}" height="{height}"', markup)

    def test_wrap_avoids_orphan_punctuation_and_split_brackets(self):
        self.assertEqual(p.wrap('ゆるキャン△ SEASON２', 18, 2), ['ゆるキャン△', 'SEASON２'])
        self.assertEqual(p.wrap('生徒会にも穴はある！', 18, 2), ['生徒会にも穴はある！'])
        self.assertEqual(p.wrap('からかい上手の（元）高木さん', 18, 2), ['からかい上手の', '（元）高木さん'])

    def test_github_twin_cards_share_equal_height(self):
        for theme in ('light', 'dark'):
            stats_h = p.ET.parse(p.ASSETS/f'github/stats.{theme}.svg').getroot().get('height')
            langs_h = p.ET.parse(p.ASSETS/f'github/languages.{theme}.svg').getroot().get('height')
            self.assertEqual(stats_h, langs_h)

    def test_requested_copy_is_removed_and_typewriter_is_animated(self):
        readme=(p.ROOT/'README.md').read_text(encoding='utf-8')
        for copy in ['项目导航 · 文字版','公开档案中的游戏','收藏与进度来自','最近成功更新：','素材与维护','steampowered','steamcommunity','trakt.tv']:
            self.assertNotIn(copy, readme)
        self.assertIn('duke_desu@proton.me', readme)
        self.assertIn('design/badge-email.light.svg', readme)
        self.assertIn('design/badge-anilist.light.svg', readme)
        svg=p.ET.parse(p.ASSETS/'design/typing.light.svg').getroot()
        self.assertEqual(len(svg.findall('.//'+p.NS+'g')), 2)
        self.assertTrue(any(a.get('attributeName')=='width' and a.get('calcMode')=='discrete' for a in svg.iter(p.NS+'animate')))
        self.assertIn('design/typing.light.svg', readme)


if __name__=='__main__':unittest.main()
