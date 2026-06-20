# v4.1.2 修复记录 — 速度优化 + 去重下载 + 弹窗处理

> **日期:** 2026-06-12
> **场景:** 连续运行 v4.1.1，用户反馈等待时间长、重复下载、弹窗阻挡

---

## 改进 1：去掉重复 cost 验证（每张图省 5 秒）

### 问题
上传成功后，`aupload_file_with_reset` 已经花了最多 30 秒等 cost>=3。返回 True 后，主循环又调了一次 `acheck_cost_after_upload`，再等 5 秒循环确认 cost。两次验证完全重复。

### 修复
把 `acheck_cost_after_upload(page)` 改成 `aget_cost(page)`，瞬间读取，不做等待：

```python
# 原来：等 5 秒
cost = await acheck_cost_after_upload(page)

# 现在：瞬间读取
cost = await aget_cost(page)
```

### 风险分析
`aupload_file_with_reset` 返回 True 前已确认 cost>=3。上传成功后 cost 不会自己变掉。去掉 5 秒等待是安全的。

---

## 改进 2：aensure_no_generating 快速通道（每张图省 5 秒）

### 问题
`aensure_no_generating` 函数在首次检测到没有生成任务时，仍然要执行 `await asyncio.sleep(5)` 做二次确认，白白等 5 秒。

### 根因
代码结构问题：`if waited > 0` 的打印被绕过后，直接进入无条件 `sleep(5)`：

```python
if has_gen:
    # 有生成 → sleep(2)
    ...
if waited > 0:        # 第一次进来 waited=0，跳过
    print(...)
await asyncio.sleep(5)  # ← 无条件！每次都执行
waited += 5
# 然后做二次确认
```

### 修复
在函数开头加快速检测通道：首次检查无 Generating 且无 loading placeholder → 直接 return：

```python
# 快速检测，没生成直接返回
try:
    if not await page.evaluate("() => document.body.innerText.includes('Generating')"):
        ph = page.locator("[data-testid='agent-image-loading-placeholder']")
        if await ph.count() == 0 or not await ph.first.is_visible():
            return True
except:
    pass
```

### 风险分析
- 生成完成是靠积分精确减 3 判断的，不是靠检测 Generating 文字
- 积分减 3 后已在生成循环里调过一次 `aensure_no_generating` 做二次确认
- 到下一张图时又过了好几秒，页面早就稳定了

---

## 改进 3：参考图面板展开缩短（每张图省 1.5 秒）

### 问题
`aensure_ref_panel_open` 打开参考图面板后等 2 秒让面板展开。但面板基本瞬间就展开。

### 修复
```python
# 原来
await page.wait_for_timeout(2000)

# 现在
await page.wait_for_timeout(500)
```

---

## 改进 4：下载 md5 去重（防止无限重复下载）

### 问题
脚本积分<3 时统一下载 canvas 上所有图片。但 Lovart 的 canvas 会**累积**历史生成图（不会自动清理），每次统一下载都把之前下载过的图又下一遍。日积月累导致 Lovart/ 目录堆满重复文件。

用户发现 421 张里 316 张是重复的（md5 相同），全是同一批 canvas 图反复下载。

### 修复
在 `adownload_batch` 中，下载前先计算图片的 md5，与 Lovart/ 目录已有文件对比：

```python
# 计算当前图片的 md5
raw_bytes = base64.b64decode(data)
img_md5 = hashlib.md5(raw_bytes).hexdigest()

# 检查是否已有相同内容的文件
already_have = False
for f in OUT.iterdir():
    if f.suffix == ".png":
        try:
            if hashlib.md5(f.read_bytes()).hexdigest() == img_md5:
                already_have = True
                break
        except:
            pass

if already_have:
    continue  # 跳过下载
```

### 性能说明
每次下载前扫描 Lovart/ 目录计算 md5。105 张图时扫描一次约 0.3 秒，可接受。如果文件数上万可能需要优化（建 md5 索引），但当前规模没问题。

---

## 改进 5：弹窗自动关闭

### 问题
Lovart 弹出"2026 年中限时大促"年会员促销弹窗，阻断页面交互，脚本无法点击上传按钮。

### 修复
在 `aupload_file_with_reset` 的弹窗关闭选择器列表中加入 `button:has-text("暂时跳过")`：

```python
for sel in [
    'button:has-text("跳过")',
    'button:has-text("暂时跳过")',      # ← 新增
    '[role="dialog"] button[aria-label="Close"]',
    '[role="dialog"] button:last-child'
]:
```

---

## 验证结果

### 本次运行验证
- **速度提升**：每张图节省约 11.5 秒（5+5+1.5）
- **去重验证**：新版脚本启动后未产生新的重复文件
- **弹窗处理**：手动点击"暂时跳过"后生效，下次弹窗自动关闭
- **积分不足自动等待**：积分 2 → 下载已有结果（跳过重复）→ 等待充值

### 未解决的问题
- 背景模式输出捕获延迟（Hermes 工具限制，不影响脚本功能）
- 下载时需扫描全目录 md5，文件超多时可能变慢
