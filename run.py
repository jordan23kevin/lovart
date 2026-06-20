import json, re, time, sys, base64, hashlib, glob as _glob, subprocess, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

PROMPT=Path(_glob.glob(r"E:\Codex\skills\lovart-skill\prompts\*.md")[0])
SRC=Path(r"D:\Semems\2印花\ai")
OUT=SRC/"Lovart"
ARCHIVE=SRC/"归档"
TRACK=SRC/".lovart_track.json"
pt=PROMPT.read_text(encoding="utf-8")
pt=re.sub(r"^#{1,6}\s+","",pt,flags=re.MULTILINE)
pt=re.sub(r"\*{1,2}(.+?)\*{1,2}",r"\1",pt)
pt=re.sub(r"`(.+?)`",r"\1",pt)
pt=pt.strip()
OUT.mkdir(parents=True,exist_ok=True)
ARCHIVE.mkdir(parents=True,exist_ok=True)

# ===== 积分与成本常量 =====
CREDITS_PER_IMAGE = 3     # 每生成一张图消耗的积分
MIN_CREDITS = 3           # 最低积分阈值（低于此值停止）
COST_TARGET = 3           # 上传1张参考图后 submit 按钮应显示的值
GENERATION_TIMEOUT = 120  # 等待单次生成的最长秒数（加长防误判）
UPLOAD_RETRIES = 3        # 上传失败最大重试次数
CDP_URL = "http://localhost:9223"
# =========================

def _nat_key(s):
    """自然排序key：img2.png < img10.png，和Windows资源管理器顺序一致"""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', str(s))]

def ensure_chrome_cdp():
    """检测9222端口上是否是Chrome。如果不是，启动Chrome带9222端口。"""
    try:
        r = urllib.request.urlopen(CDP_URL + "/json/version", timeout=3)
        d = json.loads(r.read())
        ua = d.get("User-Agent", "")
        if "Chrome" in ua and "Edg" not in ua:
            print(f"[CDP] Chrome already on 9222", flush=True)
            return True
        print(f"[CDP] Port 9222 is not Chrome (UA={ua[:40]}...), need restart", flush=True)
    except Exception as e:
        print(f"[CDP] Port 9222 not reachable: {e}, starting Chrome...", flush=True)

    # 杀死现有 msedge.exe / chrome.exe 释放9222
    subprocess.run(["taskkill", "/F", "/IM", "msedge.exe"], capture_output=True)
    subprocess.run(["taskkill", "/F", "/IM", "chrome.exe"], capture_output=True)
    time.sleep(3)

    chrome_path = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    if not Path(chrome_path).exists():
        chrome_path = r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
    user_data = r"C:\Users\Administrator\AppData\Local\Google\Chrome\User Data"

    subprocess.Popen([
        chrome_path,
        "--remote-debugging-port=9222",
        "--remote-allow-origins=*",
        f"--user-data-dir={user_data}",
        "--no-first-run",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(5)

    for _ in range(10):
        try:
            r = urllib.request.urlopen(CDP_URL + "/json/version", timeout=3)
            d = json.loads(r.read())
            if "Chrome" in d.get("User-Agent", "") and "Edg" not in d.get("User-Agent", ""):
                print(f"[CDP] Chrome started on 9222", flush=True)
                return True
        except: pass
        time.sleep(1)
    print(f"[CDP] Chrome failed to start on 9222", flush=True)
    return False

def md5(p): return hashlib.md5(Path(p).read_bytes()).hexdigest()

def get_c(p):
    """读取用户当前积分余额。返回整数，失败返回 -1。"""
    try:
        t=p.locator("[data-testid='user-profile-trigger']").first.text_content()
        return int(''.join(c for c in t if c.isdigit()))
    except: return -1

def get_cost(p):
    """读取 submit 按钮上的预计消耗积分。
    返回:
      3  = 检测到 1 张参考图（正常上传完成）
      0  = 未检测到图片
      >3 = 有多张参考图（需要清理）
    """
    try:
        t=p.locator("[data-testid='agent-image-generator-submit-button']").first.text_content()
        n=int(''.join(c for c in t if c.isdigit()))
        return n if 0<n<100 else 0
    except: return 0

def check_error(p):
    try:
        msg=p.locator('[data-testid*="agent-message"]').last
        if msg.count()>0:
            text=(msg.text_content() or "").lower()
            if any(kw in text for kw in["error","错误","failed","失败","sorry","抱歉"]): return True
    except: pass
    return False

def clear_reference_images(p):
    """清理参考图面板：刷新页面并等待Canvas加载"""
    p.reload()
    try:
        p.wait_for_selector("[data-testid='canvas']", timeout=15000)
    except:
        pass
    p.wait_for_timeout(3000)

def reset_quality_settings(p):
    """刷新后将质量重置为低/1:1/1张"""
    try:
        p.locator("[data-testid='agent-image-generator-multi-params-button']").first.click()
        p.wait_for_timeout(2000)
        p.locator('button:has-text("低")').first.click()
        p.wait_for_timeout(500)
        p.keyboard.press("Escape")
        p.wait_for_timeout(500)
        p.keyboard.press("Escape")
        p.wait_for_timeout(500)
        print(f"  Settings reset to low/1:1/1img", flush=True)
    except Exception as ex:
        print(f"  Settings reset failed: {ex}", flush=True)

sys.stdout.reconfigure(encoding="utf-8")

while True:

    # ===== 2. 连接浏览器 (launch Chrome normally, no CDP needed) =====
    try:
        pw = sync_playwright().__enter__()
        b = pw.chromium.launch(
            channel="chrome",
            headless=False,
            args=["--start-maximized"]
        )
        p = b.new_page()
        p.goto("https://www.lovart.ai/canvas?projectId=353990221e684e98b30726cc16cf178e", wait_until="domcontentloaded", timeout=30000)
        project_url = p.url
    except Exception as e:
        print(f"Browser launch failed: {e}, retry in 10s", flush=True)
        time.sleep(10)
        continue

    try:
        track=json.loads(TRACK.read_text()) if TRACK.exists() else {"done":[],"credits_start":0,"credits_end":0}
        done=track["done"]
        # Archive any files already tracked but still in source
        for f in list(SRC.iterdir()):
            if f.suffix.lower() in {'.png','.jpg','.jpeg','.webp','.bmp'} and hashlib.md5(f.read_bytes()).hexdigest() in done:
                try: f.replace(ARCHIVE/f.name)
                except: f.replace(ARCHIVE/f'{f.stem}_{int(time.time())}{f.suffix}')

        # ===== 3. 自然排序读取图片列表 =====
        imgs=sorted(
            [f for f in SRC.iterdir() if f.suffix.lower() in{".png",".jpg",".jpeg",".webp",".bmp"}],
            key=_nat_key
        )
        todo=[img for img in imgs if md5(img) not in done]
        if not todo: time.sleep(10); continue

        credits=get_c(p)
        if 0 < credits < MIN_CREDITS: print(f"Credits {credits} < {MIN_CREDITS}, pause 60s",flush=True); time.sleep(60); continue
        track["credits_start"]=credits; TRACK.write_text(json.dumps(track,indent=2))
        print(f"New: {len(todo)}  Balance: {credits}",flush=True)

        for i,img in enumerate(todo):
            ref=str(img); h=md5(img)
            if (ARCHIVE/img.name).exists():
                print(f"  Already in archive - skip",flush=True); done.append(h); continue
            print(f"[{i+1}/{len(todo)}] {img.name}",flush=True)

            uploaded=False
            prompt_sent=False
            generation_done=False

            for retry in range(UPLOAD_RETRIES):
                # ---- 上传参考图 ----
                if not uploaded:
                    try:
                        for sel in ['button:has-text("跳过")','[role="dialog"] button[aria-label="Close"]','[role="dialog"] button:last-child']:
                            btn=p.locator(sel).first
                            if btn.count()>0 and btn.is_visible(): btn.click(); p.wait_for_timeout(500)
                        before=len(p.locator("img").all())
                        p.locator('span:has-text("参考图")').first.click(); p.wait_for_timeout(2000)
                        with p.expect_file_chooser(timeout=15000) as fc:
                            p.locator('text="从本地上传图片"').first.click()
                        fc.value.set_files(ref)
                        time.sleep(0.5)
                        for _ in range(20):
                            time.sleep(1)
                            if len(p.locator("img").all())>before: uploaded=True; print("  Uploaded",flush=True); break
                        if not uploaded:
                            print("  Upload timeout, retry...",flush=True)
                            continue
                    except Exception as e:
                        print(f"  Upload fail: {e}, retry...",flush=True)
                        continue

                    # ---- 强制验证 cost == 3（1张参考图）----
                    cost = get_cost(p)
                    for _ in range(8):
                        time.sleep(1)
                        cost = get_cost(p)
                        if cost == COST_TARGET: break
                    if cost < COST_TARGET:
                        print(f"  Cost {cost} < 3 - image not detected, clear and retry...",flush=True)
                        clear_reference_images(p)
                        reset_quality_settings(p)
                        uploaded = False
                        continue
                    if cost > COST_TARGET:
                        print(f"  Cost {cost} > 3 - multiple refs detected, clear and retry...",flush=True)
                        clear_reference_images(p)
                        reset_quality_settings(p)
                        uploaded = False
                        continue
                    print(f"  Cost confirmed = 3", flush=True)

                # ---- 输入Prompt ----
                if not prompt_sent:
                    time.sleep(1)
                    try:
                        p.locator("textarea").first.fill(pt); p.keyboard.press("Enter")
                        prompt_sent=True
                        print("  Prompt sent", flush=True)
                    except:
                        print("  Input fail, retry...",flush=True)
                        continue

                # ---- 等待生成完成（积分真正减少，且读数有效）----
                pre=get_c(p)
                if pre < 0:
                    print(f"  Cannot read credits, wait and retry read...", flush=True)
                    for _ in range(5):
                        time.sleep(2)
                        pre = get_c(p)
                        if pre >= 0: break
                    if pre < 0:
                        print(f"  Credit read still failed after retry, skip this image", flush=True)
                        break

                print(f"  Waiting generation (pre credits={pre})...", flush=True)
                for sec in range(GENERATION_TIMEOUT):
                    time.sleep(1)
                    cur = get_c(p)
                    if cur < 0:
                        continue  # 读数失败，继续等，不能当作完成
                    if cur < pre:
                        print(f"  Done (credits {pre} -> {cur})",flush=True)
                        done.append(h)
                        track["credits_end"]=cur; TRACK.write_text(json.dumps(track,indent=2))
                        try: img.replace(ARCHIVE/img.name); print(f"  Archived",flush=True)
                        except: img.replace(ARCHIVE/f"{img.stem}_{int(time.time())}{img.suffix}")
                        generation_done = True
                        break
                    if check_error(p):
                        print("  Generation error detected, retry...", flush=True)
                        break
                else:
                    print("  Generation timeout, retry...", flush=True)
                    continue

                if generation_done:
                    break
            else:
                print(f"  Skip after {UPLOAD_RETRIES} retries",flush=True)

            if h in done:
                credits=get_c(p)
                if 0 < credits < MIN_CREDITS: print(f"Credits {credits} < {MIN_CREDITS}, pause 60s",flush=True); time.sleep(60); continue

        # ---- 下载本轮生成的图片 ----
        for j,im in enumerate(p.locator("[data-testid='canvas'] img").all()):
            try:
                src=im.get_attribute("src")
                if src:
                    src=src.split("?")[0]
                    data=p.evaluate("""async(u)=>{const r=await fetch(u);const b=await r.blob();return await new Promise((rs,rj)=>{const rd=new FileReader();rd.onload=()=>rs(rd.result.split(',')[1]);rd.onerror=rj;rd.readAsDataURL(b)})}""",src)
                    Path(str(OUT/f"img_{j+1:02d}.png")).write_bytes(base64.b64decode(data))
                    print(f"  [{j+1}] ok",flush=True)
            except: pass

        if get_c(p)<MIN_CREDITS: print(f"Balance {get_c(p)} < {MIN_CREDITS}, pause 60s",flush=True); time.sleep(60); continue
        print("Done, monitoring...",flush=True)
    except Exception as e:
        print(f"Processing error: {e}, reconnecting...", flush=True)
    finally:
        try: pw.__exit__(None, None, None)
        except: pass
