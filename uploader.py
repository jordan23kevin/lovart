# uploader.py — 工业级上传模块
# 策略1: hidden input hack（无弹窗）
# 策略2: expect_file_chooser fallback（秒关弹窗）
# 全 async，无 os.system，无编码风险

from playwright.async_api import Page

HACK_INPUT_ID = "__pw_file_input"
HACK_INPUT_SEL = "#" + HACK_INPUT_ID


async def ensure_hack_input(page: Page):
    """确保页面中存在 hidden file input"""
    exists = await page.locator(HACK_INPUT_SEL).count()
    if exists == 0:
        await page.evaluate("""
            (id) => {
                const inp = document.createElement('input');
                inp.type = 'file';
                inp.id = id;
                inp.style.display = 'none';
                document.body.appendChild(inp);
            }
        """, HACK_INPUT_ID)


async def upload_hack(page: Page, file_paths: list) -> bool:
    """策略1: 通过 hidden input 注入文件，完全不弹窗"""
    try:
        await ensure_hack_input(page)
        fi = page.locator(HACK_INPUT_SEL)
        await fi.set_input_files(file_paths)
        # Dispatch change event so Lovart detects the file
        await page.evaluate("""
            (id) => {
                const inp = document.getElementById(id);
                if (inp) inp.dispatchEvent(new Event('change', { bubbles: true }));
            }
        """, HACK_INPUT_ID)
        return True
    except Exception:
        return False


async def upload_chooser(page: Page, trigger_sel: str, file_paths: list) -> bool:
    """策略2: 通过 expect_file_chooser 上传，弹窗瞬间关掉"""
    try:
        async with page.expect_file_chooser(timeout=15000) as fc_info:
            await page.locator(trigger_sel).first.click()
        fc = await fc_info.value
        await fc.set_files(file_paths)
        return True
    except Exception:
        return False


async def upload_files(page: Page, trigger_sel: str, file_paths: list) -> bool:
    """统一上传入口：hidden input -> file_chooser fallback"""
    # 策略1: hidden input hack
    if await upload_hack(page, file_paths):
        return True
    # 策略2: file_chooser fallback
    if await upload_chooser(page, trigger_sel, file_paths):
        return True
    raise RuntimeError("All upload strategies failed")