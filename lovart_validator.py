#!/usr/bin/env python3
"""Validator — 纯验证层。4种验证类型，全部使用 wait_for 机制，零 sleep。"""

from playwright.async_api import expect


class Validator:
    def __init__(self, page):
        self.page = page
    """纯验证层：只做验证，不修改状态，不执行动作。

    四种验证类型：
      element — 页面元素出现/消失
      data    — 文本内容/字段值匹配
      count   — 元素数量匹配
      status  — 自定义条件（积分、余额等）
    """

    def __init__(self, page):
        self.page = page

    # ── 元素验证 ──────────────────────────────────────

    async def verify_element(self, selector: str, visible: bool = True, timeout: int = 20000):
        state = "visible" if visible else "hidden"
        await self.page.wait_for_selector(selector, state=state, timeout=timeout)

    async def verify_element_count(self, selector: str, count: int, timeout: int = 20000):
        await expect(self.page.locator(selector)).to_have_count(count, timeout=timeout)

    # ── 数据验证 ──────────────────────────────────────

    async def verify_data(self, selector: str, expected: str, timeout: int = 20000):
        await expect(self.page.locator(selector).first).to_have_text(expected, timeout=timeout)

    async def verify_data_contains(self, selector: str, substring: str, timeout: int = 20000):
        async def check():
            text = (await self.page.locator(selector).first.text_content() or "")
            return substring in text
        await self.page.wait_for_function(check, timeout=timeout)

    async def verify_data_custom(self, fn, timeout: int = 20000):
        await self.page.wait_for_function(fn, timeout=timeout)

    # ── 数量验证 ──────────────────────────────────────

    async def verify_count(self, selector: str, expected: int, timeout: int = 20000):
        await expect(self.page.locator(selector)).to_have_count(expected, timeout=timeout)

    async def verify_count_increased(self, selector: str, before: int, timeout: int = 20000):
        async def check():
            return len(await self.page.locator(selector).all()) > before
        await self.page.wait_for_function(check, timeout=timeout)

    # ── 状态验证 ──────────────────────────────────────

    async def verify_status(self, condition_fn, timeout: int = 60000):
        await self.page.wait_for_function(condition_fn, timeout=timeout)

    async def verify_credits_decreased(self, selector: str, before: int, timeout: int = 60000):
        async def check():
            t = (await self.page.locator(selector).first.text_content() or "0")
            n = int("".join(c for c in t if c.isdigit())) if any(c.isdigit() for c in t) else 0
            return n < before
        await self.page.wait_for_function(check, timeout=timeout)

    async def verify_visible(self, selector: str, timeout: int = 20000):
        await self.page.wait_for_selector(selector, state="visible", timeout=timeout)