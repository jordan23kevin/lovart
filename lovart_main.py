#!/usr/bin/env python3
"""Lovart 全自动生图 — 主入口（工业级执行层）

用法:
  python lovart_main.py             连真实浏览器跑
  python lovart_main.py --headless  模拟测试（不连浏览器）
  python lovart_main.py --once      只处理一张图
"""

import logging, sys, time
from pathlib import Path

logging.basicConfig(level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
logger = logging.getLogger("lovart.main")

REGISTRY = Path(__file__).parent / "lovart_command_registry.yaml"


async def main():
    import asyncio
    args = set(sys.argv[1:])
    headless = "--headless" in args
    once = "--once" in args

    from lovart_state_machine import StateMachine
    from lovart_executor import BrowserExecutor, SystemExecutor
    from lovart_validator import Validator

    loop_count = 0

    while loop_count < 10000:
        loop_count += 1
        logger.info("=== State machine loop %d ===" % loop_count)

        sm = StateMachine(str(REGISTRY))
        sm.ctx["source_dir"] = "D:/Semems/2印花/ai"
        sm.ctx["output_dir"] = "D:/Semems/2印花/ai/Lovart"
        sm.ctx["prompt_path"] = str(Path(__file__).parent / "prompt.md")

        pw = None
        try:
            if headless:
                logger.info("Headless mode")
                browser = SimulatedBrowser()
                validator = SimValidator()
            else:
                logger.info("Connecting to Chrome CDP...")
                from playwright.async_api import async_playwright
                pw = await async_playwright().__aenter__()
                br = await pw.chromium.connect_over_cdp("http://localhost:9222")
                page = None
                for ctx in br.contexts:
                    for pg in ctx.pages:
                        if "canvas" in pg.url and "projectId" in pg.url:
                            page = pg
                            break
                if not page:
                    logger.error("No Canvas page. Retry in 10s...")
                    time.sleep(10)
                    continue
                logger.info("Canvas: %.80s", page.url)
                browser = BrowserExecutor(page)
                validator = Validator(page)

            fs = SystemExecutor()
            sm.setup(browser, fs, validator)

            logger.info("=== Start ===")
            await sm.step()  # INIT -> READY

            inner_loop = 0
            while inner_loop < 200:
                inner_loop += 1
                final = await sm.run_until("COMPLETED", max_steps=50)
                logger.info("Result: %s", final)
                print(sm.summary())

                if final == "COMPLETED":
                    sm.set_state("READY")
                    if once:
                        return
                    continue
                else:
                    logger.warning("Stopped at %s, restarting...", final)
                    break

        except Exception as e:
            logger.error("Error: %s, reconnecting...", e)
        finally:
            if pw is not None:
                try: await pw.__aexit__(None, None, None)
                except: pass
            if not headless:
                time.sleep(5)

class SimulatedBrowser:
    """模拟 BrowserExecutor — 用于 headless 模式验证状态机"""

    class FakePage:
        def __init__(self):
            self.locator = lambda s: self.FakeLocator(s)

        class FakeLocator:
            def __init__(self, sel):
                self.sel = sel
            @property
            def first(self): return self
            async def click(self): pass
            async def fill(self, v): pass
            async def hover(self): pass
            async def count(self): return 1
            async def text_content(self): return "74"
            async def all(self): return []
            async def set_input_files(self, p): pass
            async def bounding_box(self): return None
            async def wait_for(self, **kw): pass

        async def evaluate(self, js, arg=None): return ""
        async def wait_for_selector(self, **kw): pass
        async def wait_for_function(self, **kw): pass
        @property
        def keyboard(self): 
            class K:
                def press(self, k): pass
            return K()
        def press(self, k): pass
        def expect_file_chooser(self, **kw):
            class FC:
                class Value:
                    @staticmethod
                    async def set_files(p): pass
                async def __aenter__(self): self.value = self.Value(); return self
                async def __aexit__(self, *a): pass
            return FC()
        @property
        def mouse(self): 
            class M:
                def move(self, x, y): pass
            return M()
        def move(self, x, y): pass
        async def wait_for_timeout(self, t): pass

    def __init__(self):
        self.page = self.FakePage()
        self._credits = 74

    async def click(self, s):
        pass

    async def input_text(self, s, v):
        pass

    async def set_input_files(self, fp, trigger_selector=None):
        pass

    async def read_text(self, s):
        if 'submit' in s.lower() or 'cost' in s.lower():
            return '3'
        if 'credit' in s.lower() or 'trigger' in s.lower() or 'profile' in s.lower():
            return str(self._credits)
        return str(self._credits)

    async def fetch_image(self, src, save):
        Path(save).write_bytes(b"x" * 100)

    async def mouse_hover(self, s):
        pass

    async def press_enter(self):
        self._credits -= 3  # simulate credit decrease

    async def evaluate(self, js, arg=None):
        return ""
    async def count_elements(self, s):
        return 3
    async def has_element(self, s):
        return True
    async def get_attribute(self, s, a):
        return "https://example.com/img.png"


class SimValidator:
    def __init__(self):
        pass
    def verify_element(self, *a, **kw): pass
    def verify_data(self, *a, **kw): pass
    def verify_count(self, *a, **kw): pass
    def verify_status(self, *a, **kw): pass
    def verify_credits_decreased(self, *a, **kw): pass
    def verify_visible(self, *a, **kw): pass
    def verify_data_custom(self, *a, **kw): pass


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())