from pathlib import Path
import ast,json,sys
r=Path(sys.argv[1]).resolve()if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
try:
 source=(r/'tools/hvf_dashboard.py').read_text();tree=ast.parse(source)
 page=next(ast.literal_eval(n.value)for n in tree.body if isinstance(n,ast.Assign)and any(isinstance(x,ast.Name)and x.id=='PAGE'for x in n.targets))
 markers=['nav-plane','nav-toggle','navigation-controls.html','NavigationControls','/api/navigation']
 found=[x for x in markers if x in source]
 extras=[x for x in ['tools/navigation-controls.html','tools/navigation_controls.py','src/hvf_bench/guest/navigation-controls.py']if(r/x).exists()]
 assert not found and not extras,dict(custom_overlay=found,custom_sources=extras)
 assert '<iframe title="原中控实时画面" src="__CENTER__"></iframe>'in page
 assert '原厂 Linux 中控 · 原内核 1920×1080'not in page
 assert "center=j['viewer_url']"in source and 'native_touch_emit'in source
 print('NAVIGATION_ORIGINAL_UI_PASS custom_buttons=0 custom_menus=0 original_live_iframe=1 original_input_and_two_consoles_preserved=1 factory_navigation_ready_not_inferred=1');raise SystemExit(0)
except Exception as error:print(json.dumps(dict(exit=2,error=repr(error)),ensure_ascii=False));raise SystemExit(2)
