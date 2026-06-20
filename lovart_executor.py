#!/usr/bin/env python3
"""Lovart Browser Executor v1.0"""
import base64, json, logging, re, time
from pathlib import Path

logger = logging.getLogger('lovart.exec')

SRC = Path(r"D:\Semems印花i")
OUT = SRC / 'Lovart'
ARCHIVE = SRC / '归档'
TRACK = SRC / '.lovart_track.json'
PROMPT_FILE = Path(r"E:\Codex\完美运行脚本\Lo\prompt.md")

class SimulatedExecutor:
    def __init__(self):
        self.log = []
        class FP:
            def locator(self, s):
                class L:
                    async def count(self): return 0
                    @property
                    def first(self): return self
                    async def all(self): return []
                    async def text_content(self): return '3'
                    async def click(self): pass
                    async def fill(self, v): pass
                    async def set_input_files(self, p): pass
                    async def wait_for(self, **kw): pass
                return L()
            async def evaluate(self, *a): return ''
            async def wait_for_selector(self, *a, **kw): pass
            async def wait_for_function(self, *a, **kw): pass
            async def keyboard(self):
                class K:
                    async def press(self, k): pass
                return K()
            async def reload(self): pass
            @property
            def mouse(self):
                class M:
                    async def move(self, x, y): pass
                return M()
            async def wait_for_timeout(self, t): pass
            def expect_file_chooser(self, **kw):
                class FC:
                    class V:
                        @staticmethod
                        def set_files(p): pass
                    async def __aenter__(self): self.value = self.V(); return self
                    async def __aexit__(self, *a): pass
                return FC()
        self.page = FP()

    async def click(self, s): pass
    async def input_text(self, s, v): pass
    async def set_input_files(self, fp, ts=None): pass
    async def mouse_hover(self, s): pass
    async def press_enter(self): pass
    async def fetch_image(self, src, save): Path(save).write_bytes(b"x"*100)
    async def evaluate(self, js, arg=None): return ''
    async def get_attribute(self, s, a): return 'test'
    async def read_text(self, s): tc = await self.page.locator(s).first.text_content(); return str(tc) if tc else ""
    async def has_element(self, s): return True
    async def count_elements(self, s): return 3

    async def execute(self, cmd, ctx, img_ctx):
        self.log.append(cmd.name)
        ctx.setdefault('credits', 74)
        ctx.setdefault('done', set())
        d = {
            'detect_canvas_page': lambda: {'found':True,'url':'test'},
            'close_popup': lambda: {'popups_closed':0},
            'reset_upload_panel': lambda: {'closed':True,'method':'sim'},
            'load_next_image': lambda: self._load(ctx, img_ctx),
            'compute_md5': lambda: {'md5':'a'*32},
            'open_upload_panel': lambda: {'opened':True},
            'upload_file': lambda: {'uploaded':True},
            'ensure_single_reference': lambda: {'cost':3,'ok':True},
            'input_prompt': lambda: {'filled':True},
            'trigger_generation': lambda: {'sent':True},
            'wait_generation_complete': lambda: self._wait(ctx),
            'collect_generated_images': lambda: {'count':3,'sources':['u1']},
            'download_images': lambda: self._dl(ctx),
            'archive_source': lambda: {'archived':True},
            'mark_done': lambda: {'done':True,'md5':'a'*32},
            'check_credit': lambda: {'credits':ctx.get('credits',74)},
            'ensure_credit': lambda: {'enough':ctx['credits']>=3,'credits':ctx['credits']},
        }
        h = d.get(cmd.name)
        return await h() if h else {'executed':cmd.name}

    async def _load(self, ctx, img_ctx):
        img_ctx['file']='test.png'; img_ctx['md5']='a'*32
        return {'found':True,'file':'test.png','remaining':5}
    async def _wait(self, ctx):
        b = ctx.get('credits',74); ctx['credits'] = b-3
        return {'done':True,'credits_before':b,'credits_after':ctx['credits']}
    async def _dl(self, ctx):
        o = Path(ctx.get('output_dir','lovart_out'))
        o.mkdir(parents=True, exist_ok=True)
        for i in range(3):
            (o / ('img_%02d.png'%(i+1))).write_bytes(b'x'*100)
        return {'downloaded':3,'total':3}

class BrowserExecutor:
    def __init__(self, page):
        self.page = page
    async def click(self, s): await self.page.locator(s).first.click()
    async def input_text(self, s, v): await self.page.locator(s).first.fill(v)
    async def set_input_files(self, fp, ts=None):
        if ts:
            async with self.page.expect_file_chooser(timeout=15000) as fc:
                await self.page.locator(ts).first.click()
            await (await fc.value).set_files(fp)
    async def read_text(self, s): return await self.page.locator(s).first.text_content() or ''
    async def fetch_image(self, src, save):
        from pathlib import Path
        import base64
        data = await self.page.evaluate('async(u)=>{const r=await fetch(u);const b=await r.blob();return await new Promise((rs,rj)=>{const rd=new FileReader();rd.onload=()=>rs(rd.result.split(",")[1]);rd.onerror=rj;rd.readAsDataURL(b)})}', src)
        Path(save).write_bytes(base64.b64decode(data))
    async def mouse_hover(self, s): await self.page.locator(s).first.hover()
    async def press_enter(self): await self.page.keyboard.press('Enter')
    async def has_element(self, s): return await self.page.locator(s).first.count() > 0
    async def count_elements(self, s): return len(await self.page.locator(s).all())
    async def get_attribute(self, s, a): return await self.page.locator(s).first.get_attribute(a)
    async def evaluate(self, js, arg=None): return await self.page.evaluate(js, arg)

class SystemExecutor:
    @staticmethod
    def read_file(p): return Path(p).read_text(encoding='utf-8')
    @staticmethod
    def write_file(p, c): Path(p).write_text(c, encoding='utf-8')
    @staticmethod
    def read_json(p):
        pp = Path(p)
        return json.loads(pp.read_text()) if pp.exists() else {'done':[]}
    @staticmethod
    def write_json(p, d):
        Path(p).write_text(json.dumps(d, indent=2, ensure_ascii=False))
    @staticmethod
    def move_file(src, dst):
        p = Path(src); d = Path(dst)
        if d.exists():
            d = d.parent / ('%s_%d%s' % (p.stem, int(time.time()), p.suffix))
        p.replace(d); return str(d)
    @staticmethod
    def list_images(d):
        exts = {'.png','.jpg','.jpeg','.webp','.bmp'}
        return sorted([f for f in Path(d).iterdir() if f.suffix.lower() in exts])
    @staticmethod
    def compute_md5(p):
        import hashlib
        return hashlib.md5(Path(p).read_bytes()).hexdigest()
