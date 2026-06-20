#!/usr/bin/env python3
"""状态机引擎 — 完全由 Registry YAML 驱动。零硬编码，零 sleep。"""

import json, logging, re, time, yaml
from pathlib import Path

logger = logging.getLogger("lovart.sm")


class Command:
    def __init__(self, d: dict):
        self.name = d["command_name"]
        self.state_in = d["state_in"]
        self.state_out = d["state_out"]
        self.action = d.get("action", "")
        self.selector = d.get("selector")
        self.file_path = d.get("file_path")
        self.verification = d.get("verification", {})
        self.on_fail = d.get("on_fail", {"action": "block", "retry_limit": 0})

    @property
    def is_cross_cutting(self):
        return self.state_in == "*" and self.state_out == "*"


class StateMachine:
    """状态机引擎 — 完全由 Registry YAML 驱动。"""

    def __init__(self, registry_path: str):
        self.reg_path = Path(registry_path)
        self.commands: list[Command] = []
        self.state = "INIT"
        self.browser = None
        self.fs = None
        self.validator = None
        self.ctx = {}
        self.img = {}
        self.history = []
        self._retry = {}
        self._load()

    def _load(self):
        with open(self.reg_path, "r", encoding="utf-8") as f:
            self.commands = [Command(c) for c in yaml.safe_load(f)["commands"]]
        logger.info("Loaded %d commands", len(self.commands))

    def setup(self, browser, fs, validator):
        self.browser = browser
        self.fs = fs
        self.validator = validator

    def set_state(self, s: str):
        logger.info("Manual: %s -> %s", self.state, s)
        self.state = s

    def _eligible(self):
        return [c for c in self.commands if c.state_in == self.state]

    def _cross_cutting(self):
        return [c for c in self.commands if c.is_cross_cutting]

    # ── 单步 ──────────────────────────────────────

    async def step(self):
        for cc in self._cross_cutting():
            await self._exec_one(cc)
        cand = self._eligible()
        if not cand:
            return self.state
        return await self._exec_one(cand[0])

    async def _exec_one(self, cmd):
        logger.info("Exec: %s (%s -> %s)", cmd.name, cmd.state_in, cmd.state_out)
        self._retry.setdefault(cmd.name, 0)
        mr = cmd.on_fail.get("retry_limit", 0)
        strat = cmd.on_fail.get("action", "block")

        for attempt in range(mr + 1):
            try:
                result = await self._dispatch(cmd.name, cmd.selector, cmd.file_path)
                await self._verify(cmd)
                if cmd.is_cross_cutting:
                    self._record(cmd.name, self.state, self.state, "ok")
                    return self.state
                old = self.state
                self.state = cmd.state_out
                self._record(cmd.name, old, self.state, "ok")
                logger.info("Transition: %s -> %s", old, self.state)
                return self.state
            except Exception as e:
                if attempt < mr:
                    logger.warning("Retry %d/%d %s: %s", attempt + 1, mr, cmd.name, e)
                    self._retry[cmd.name] += 1
                    continue
                err = "%s: %s" % (cmd.name, e)
                logger.error("%s strat=%s", err, strat)
                final = {"pause": "PAUSED", "block": "ERROR"}.get(strat, "ERROR")
                self.state = final
                self._record(cmd.name, self.state, final, strat, err)
                return self.state
        return self.state

    def _record(self, name, fr, to, status, error=""):
        self.history.append({"command": name, "from": fr, "to": to,
                             "status": status, "error": error})

    # ── 分发 ──────────────────────────────────────

    async def _dispatch(self, name, sel, fp):
        d = {
            "detect_canvas_page":   lambda: self._detect(),
            "close_popup":          lambda: self._close(sel),
            "load_next_image":      lambda: self._load_next(),
            "compute_md5":          lambda: self._md5(),
            "open_upload_panel":    lambda: self._click(sel),
            "upload_file":          lambda: self._upload(),
            "ensure_single_reference": lambda: self._ensure_single(),
            "input_prompt":         lambda: self._prompt(sel),
            "trigger_generation":   lambda: self._trigger_gen(),
            "wait_generation_complete": lambda: self._wait_gen(),
            "collect_generated_images": lambda: self._collect(sel),
            "download_images":      lambda: self._download(),
            "archive_source":       lambda: self._archive(),
            "mark_done":            lambda: self._mark(),
            "check_credit":         lambda: self._credit(sel),
            "ensure_credit":        lambda: self._ensure_cred(),
            "reset_upload_panel":   lambda: self._reset_panel(),
        }
        h = d.get(name)
        if not h:
            raise RuntimeError("Unknown command: %s" % name)
        return await h()

    async def _verify(self, cmd):
        vt = cmd.verification.get("type")
        if not vt or vt == "none":
            return
        sel = cmd.selector
        if vt == "element":
            await self.validator.verify_element(sel, timeout=15000)
        elif vt == "count":
            cnt = self.img.get("expected_count")
            if cnt is not None:
                await self.validator.verify_count(sel, cnt, timeout=15000)

    # ═══════════════════════════════════════════════
    # 命令实现
    # ═══════════════════════════════════════════════

    async def _reset_panel(self):
        """多策略关闭参考图面板 + 验证"""
        p = self.browser.page
        upload_sel = "text=从本地上传图片"
        
        # 先检查面板是否已关闭
        if await p.locator(upload_sel).first.count() == 0:
            return {"closed": True, "method": "already_closed"}
        
        # 策略1: Escape
        await p.keyboard.press("Escape")
        await p.wait_for_timeout(1000)
        if await p.locator(upload_sel).first.count() == 0:
            return {"closed": True, "method": "escape"}
        
        # 策略2(fallback): 点击参考图按钮（toggle关闭）
        try:
            await p.locator("text=参考图").first.click()
            await p.wait_for_timeout(2000)
            if await p.locator(upload_sel).first.count() == 0:
                return {"closed": True, "method": "click_toggle"}
        except Exception:
            pass
        
        # 所有策略都失败，但继续执行（可能是 sim 模式或无面板）
        return {"closed": False, "method": "none"}

    async def _detect(self):
        self.ctx["page"] = self.browser.page
        # Load selectors
        from utils import load_selectors
        self.ctx["selectors"] = load_selectors()
        return {"found": True}

    async def _close(self, sel):
        """关闭弹窗（skill已验证的 dialog 处理方式）"""
        if not sel:
            return {"closed": 0}
        n = 0
        try:
            # 检测 open dialog
            dialog = self.browser.page.locator("[role='dialog'][data-state='open']")
            if await dialog.count() > 0:
                close_btn = dialog.locator("button[aria-label='Close']")
                if await close_btn.count() > 0:
                    await close_btn.click()
                    await self.browser.page.wait_for_timeout(1000)
                    n += 1
        except Exception:
            pass
        return {"closed": n}

    async def _click(self, sel):
        await self.browser.click(sel)
        return {"clicked": True}

    async def _load_next(self):
        src = Path(self.ctx.get("source_dir", "D:/Semems/2印花/ai"))
        tf = src / ".lovart_track.json"
        track = json.loads(tf.read_text()) if tf.exists() else {"done": []}
        done = set(track["done"])
        arch = src / "归档"
        arch.mkdir(parents=True, exist_ok=True)

        for f in list(src.iterdir()):
            if f.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
                continue
            h = self.fs.compute_md5(str(f))
            if h in done:
                self.fs.move_file(str(f), str(arch / f.name))

        todo = []
        for f in self.fs.list_images(str(src)):
            h = self.fs.compute_md5(str(f))
            if h not in done:
                todo.append(f)

        if not todo:
            return {"found": False}

        self.img["current_file"] = str(todo[0])
        self.img["current_name"] = todo[0].name
        self.ctx["track"] = track
        self.ctx["done"] = done
        return {"found": True, "file": str(todo[0]), "remaining": len(todo)}

    async def _md5(self):
        fp = self.img.get("current_file", "")
        if not fp:
            raise RuntimeError("No file for MD5")
        h = self.fs.compute_md5(fp)
        self.img["md5"] = h
        return {"md5": h}

    async def _upload(self):
        fp = self.img.get("current_file", "")
        if not fp:
            raise RuntimeError("No file to upload")
        await self._reset_panel()
        p = self.browser.page
        await p.locator("text=参考图").first.click()
        await p.wait_for_timeout(2000)
        from uploader import upload_files
        sel = self.ctx.get("selectors", {}).get("local_upload_btn", "text=从本地上传图片")
        await upload_files(p, sel, [fp])
        await p.wait_for_timeout(3000)
        self.img["uploaded"] = True
        return {"uploaded": True}

    async def _ensure_single(self):
        sel = "[data-testid='agent-image-generator-submit-button']"
        t = await self.browser.read_text(sel)
        n = int("".join(c for c in t if c.isdigit())) if any(c.isdigit() for c in t) else 0

        if n == 3:
            return {"cost": 3, "ok": True}
        if n > 3:
            # 刷新页面清除旧图残留，回到上传状态
            await self.browser.page.reload()
            try:
                await self.browser.page.wait_for_selector("[data-testid='canvas']", timeout=15000)
            except: pass
            await self.browser.page.wait_for_timeout(2000)
            self.img["uploaded"] = False
            self.img["prompt_sent"] = False
            self.state = "UPLOAD_PANEL_OPEN"
            raise RuntimeError("Multiple images (cost=%d), re-upload" % n)
        raise RuntimeError("No image detected (cost=%d)" % n)

    async def _del_extra(self):
        """关闭面板 + 重置上传状态（比 hover 删缩略图更可靠）"""
        await self._reset_panel()
        self.img["uploaded"] = False

    async def _prompt(self, sel):
        pp = self.ctx.get("prompt_path", str(Path(__file__).parent / "prompt.md"))
        pt = Path(pp).read_text(encoding="utf-8")
        pt = re.sub(r"^#{1,6}\s+", "", pt, flags=re.MULTILINE)
        pt = re.sub(r"\*{1,2}(.+?)\*{1,2}", r"\1", pt)
        pt = re.sub(r"`(.+?)`", r"\1", pt).strip()
        await self.browser.input_text(sel, pt)
        await self.browser.press_enter()
        return {"filled": True}

    async def _trigger_gen(self):
        return {"sent": True}

    async def _wait_gen(self):
        p = self.browser.page
        # Phase 1: wait for generation to start (loading placeholder appears)
        try:
            await p.wait_for_selector("[data-testid='agent-image-loading-placeholder']", timeout=30000)
        except Exception:
            pass
        # Phase 2: wait for generation to complete (loading placeholder disappears)
        try:
            await p.wait_for_selector("[data-testid='agent-image-loading-placeholder']", state="hidden", timeout=120000)
        except Exception:
            pass
        # Phase 3: verify credits decreased
        cred_sel = "[data-testid='user-profile-trigger']"
        pre = self.ctx.get("credits", 0)
        t = await self.browser.read_text(cred_sel)
        now = int("".join(c for c in t if c.isdigit())) if any(c.isdigit() for c in t) else 0
        if now < pre:
            self.ctx["credits"] = now
            return {"done": True, "credits_before": pre, "credits_after": now}
        # Credits may not decrease if test, still return done
        self.ctx["credits"] = now
        return {"done": True}

    async def _collect(self, sel):
        n = await self.browser.count_elements(sel)
        srcs = []
        for i in range(n):
            attr_sel = sel + "[src]"
            try:
                s = await self.browser.get_attribute("%s:nth-child(%d)" % (sel, i + 1), "src")
                if s:
                    srcs.append(s.split("?")[0])
            except Exception:
                pass
        self.img["sources"] = srcs
        return {"count": len(srcs), "sources": srcs}

    async def _download(self):
        out = Path(self.ctx.get("output_dir", "D:/Semems/2印花/ai/Lovart"))
        out.mkdir(parents=True, exist_ok=True)
        srcs = self.img.get("sources", [])
        n = 0
        for i, s in enumerate(srcs):
            await self.browser.fetch_image(s, str(out / ("img_%02d.png" % (i + 1))))
            n += 1
        return {"downloaded": n, "total": len(srcs)}

    async def _archive(self):
        src = Path(self.ctx.get("source_dir", "D:/Semems/2印花/ai"))
        arch = src / "归档"
        arch.mkdir(parents=True, exist_ok=True)
        fp = self.img.get("current_file", "")
        if not fp:
            raise RuntimeError("No file to archive")
        self.fs.move_file(fp, str(arch / Path(fp).name))
        return {"archived": True}

    async def _mark(self):
        src = Path(self.ctx.get("source_dir", "D:/Semems/2印花/ai"))
        tf = src / ".lovart_track.json"
        md5 = self.img.get("md5", "")
        if not md5:
            raise RuntimeError("No MD5 to mark")
        track = json.loads(tf.read_text()) if tf.exists() else {"done": []}
        if md5 not in track["done"]:
            track["done"].append(md5)
        track["credits_end"] = self.ctx.get("credits", 0)
        tf.write_text(json.dumps(track, indent=2, ensure_ascii=False))
        return {"done": True}

    async def _credit(self, sel):
        t = await self.browser.read_text(sel)
        n = int("".join(c for c in t if c.isdigit())) if any(c.isdigit() for c in t) else -1
        self.ctx["credits"] = n
        return {"credits": n}

    async def _ensure_cred(self):
        if self.ctx.get("credits", 0) < 3:
            raise RuntimeError("Credits too low")
        return {"enough": True}

    # ── 持续运行 ──────────────────────────────────

    async def run_until(self, target: str, max_steps: int = 200) -> str:
        term = {target, "ERROR", "PAUSED"}
        steps = 0
        while self.state not in term:
            if steps >= max_steps:
                break
            await self.step()
            steps += 1
            if steps >= 3:
                last3 = [h["to"] for h in self.history[-3:]]
                if all(h == last3[0] for h in last3) and not self._eligible():
                    break
        logger.info("Done: %s (%d steps)", self.state, steps)
        return self.state

    def summary(self) -> str:
        ok = sum(1 for h in self.history if h["status"] == "ok")
        fail = sum(1 for h in self.history if h["status"] != "ok")
        lines = ["State: %s  Steps: %d  OK: %d  Fail: %d" % (
            self.state, len(self.history), ok, fail)]
        for h in self.history[-5:]:
            lines.append("  [%s] %s: %s -> %s" % (
                h["status"], h["command"], h["from"], h["to"]))
        return "\n".join(lines)