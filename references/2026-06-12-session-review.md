# v4.1.1 修复记录 — 上传前归档 + 点空白关面板 + 日期序号命名

> **日期:** 2026-06-12
> **场景:** Lovart 自动化生图 `run_fixed.py` 连续运行，发现三个问题并修复

---

## 问题 1：重复生图

### 现象
同一张源图被多次上传到 Lovart 生成，浪费积分。

### 根因
源图在生图完成后才归档（旧代码位置：生成完成回调中 `img.replace(ARCHIVE / img.name)`）。如果脚本在生图过程中被中断（`taskkill`、`exit code 15`、手动停止），源图仍留在源目录 `D:\Semems\2印花\ai\` 中，md5 也未写入 track 文件。

下次启动脚本扫描源目录时 → 看到源图还在 → 重新上传 → 重复生图。

### 修复
**上传前先归档**：在 `for img in todo` 循环一开始，`aupload_file_with_reset` 之前，执行：

```python
archive_path = ARCHIVE / img.name
try:
    img.replace(archive_path)        # 搬去归档
    ref = str(archive_path)           # 后续上传用归档路径
    h = md5(archive_path)             # 重新计算 hash
except Exception as _ear:
    # 归档失败时回退使用原文件
    ref = str(img)
    h = md5(img)
```

### 关键点
- 不等到生图完成再归档，是一开始就归档
- 源图搬到归档文件夹后，即使脚本中途被杀，下次扫描源目录也看不到它
- 归档失败（权限/文件占用）时回退使用原文件路径，不阻塞流程
- 生图完成后只记录 md5 到 track 文件，不再搬文件（已在归档中）
- 原本的 `Already in archive - skip` 检查（line 382）仍在，确保已归档的图不会重处理

---

## 问题 2：质量面板没关闭

### 现象
选完"低"和"auto"后，质量参数面板一直开着，挡住后续操作（输入框点击、上传按钮等）。

### 根因
多次 Escape（4次、8次）只关一层子面板。Lovart 的质量面板可能有多个嵌套层（质量选择 + size 选择 + 子选项面板），Escape 一次关一层，层数不确定时关不干净。

### 修复
**点空白处关面板**：选完参数后，点 canvas 空白区域让浏览器自动关闭整个浮层组件。

```python
await page.keyboard.press("Escape")
await page.wait_for_timeout(300)
try:
    canvas = page.locator("[data-testid='canvas']").first
    if await canvas.count() > 0:
        bx = await canvas.bounding_box()
        if bx:
            await page.mouse.click(bx.x + bx.width/2, bx.y + bx.height/2)
            await page.wait_for_timeout(500)
except:
    await page.locator("body").click()
```

### 关键点
- 先 1 次 Escape 确保焦点在面板上（防止点不到空白区域）
- 点 `[data-testid='canvas']` 中央 — canvas 是页面最底层的容器元素
- 找不到 canvas 时 fallback 点 `body`
- 改了 **两处**：`areload_and_reset_params()` 和主循环质量检查

---

## 问题 3：下载文件名不规范

### 现象
下载到 Lovart/ 的文件名为 `{源文件名}_gen_XX.png`，不同批次的源图混杂，难以按日期查找。

### 修复
**日期序号命名**：`adownload_batch()` 中改为：

```python
today = datetime.now().strftime("%y%m%d")
prefix = today + "_"
max_n = 0
if OUT.exists():
    for f in OUT.iterdir():
        if f.suffix == ".png" and f.stem.startswith(prefix):
            try:
                n = int(f.stem[len(prefix):])
                if n > max_n:
                    max_n = n
            except:
                pass
out_name = f"{today}_{max_n + i + 1:02d}.png"
```

### 效果
- `260610_01.png` ~ `260610_36.png`（6月10日 36 张）
- `260611_01.png` ~ `260611_53.png`（6月11日 53 张）
- 不同日期独立编号

### 需要新增的 import
```python
from datetime import datetime
```

---

## 验证结果

### 本次运行（6月11日）
- 连接 CDP → 积分 68 → 扫描 41 张 → 流程正常
- 上传：file_chooser.set_files() 成功，cost=3
- 等待生成：积分从 68→65（pre-cur=3），检测到生成完成
- 积分降到 1 分 → `积分不足: 1分` → 统一下载 62 张
- 共 89 张生成图，已按日期序号重命名

### 自防护验证
- 旧脚本被 kill_manager 杀掉后，新启动的脚本自动杀残留
- CDP 断开后脚本进入重连循环，连上后恢复工作
