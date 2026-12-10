import streamlit as st
import streamlit.components.v1 as components
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import time
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib_fontja
import numpy as np
import pandas as pd
import requests
import streamlit as st
import yfinance as yf

# ====================================================
# 1. ページ基本設定（スマホ画面に最適化）
# ====================================================
st.set_page_config(
    page_title="My株チェッカー Pro",
    page_icon="📈",
    layout="wide",
)

APP_PASSWORD = "7777"
if st.query_params.get("auth") == APP_PASSWORD:
  st.session_state.authenticated = True

if "authenticated" not in st.session_state:
  st.session_state.authenticated = False

if not st.session_state.authenticated:
  st.markdown(
      '<div style="font-size: 20px; font-weight: bold; margin-bottom: 10px;">'
      "📈 My株チェッカー（ログイン）</div>",
      unsafe_allow_html=True,
  )
  pwd = st.text_input("パスワードを入力してください", type="password")
  if st.button("ログイン"):
    if pwd == APP_PASSWORD:
      st.session_state.authenticated = True
      st.query_params["auth"] = APP_PASSWORD
      st.rerun()
    else:
      st.error("パスワードが違います")
  st.stop()


# ====================================================
# 2. 永続化ウォッチリスト（[コード, 銘柄名, 区分, 保有株数, 取得単価]）
# ====================================================
INITIAL_WATCHLIST = [
    ["9434.T", "ソフトバンク", "【保有】通信インフラ", 1000, 213.0],
    ["9432.T", "NTT", "【保有】通信インフラ", 1000, 153.0],
    ["1414.T", "ショーボンドHD", "【保有】国策インフラ補修", 100, 1221.0],
    ["6200.T", "インソース", "【保有】人材・DX研修", 200, 638.0],
    ["5802.T", "住友電気工業", "【保有】電力・通信網", 100, 1235.5],
    ["6902.T", "デンソー", "【依頼中】自動車・モビリティ", 100, 1952.0],
    ["4828.T", "ビジネスエンジニアリング", "【依頼中】企業DX・ERP", 100, 1144.0],
    ["8593.T", "三菱HCキャピタル", "【指値待】連続増配リース", 100, 1285.0],
    ["5714.T", "DOWAホールディングス", "【レアアース】都市鉱山", 0, 0.0],
    ["5471.T", "大同特殊鋼", "【レアアース】省レアアース磁石", 0, 0.0],
    ["5711.T", "三菱マテリアル", "【レアアース】リサイクル・非鉄", 0, 0.0],
    ["4063.T", "信越化学工業", "【レアアース】磁石・半導体素材", 0, 0.0],
    ["6269.T", "三井海洋開発", "【レアアース】深海資源開発", 0, 0.0],
    ["7011.T", "三菱重工業", "【防衛】防衛装備・重工", 0, 0.0],
    ["7012.T", "川崎重工業", "【防衛】潜水艦・航空機", 0, 0.0],
    ["7013.T", "IHI", "【防衛】航空エンジン・宇宙", 0, 0.0],
    ["6503.T", "三菱電機", "【防衛】防衛レーダー・電子", 0, 0.0],
    ["6701.T", "NEC", "【防衛】防衛通信・サイバー", 0, 0.0],
    ["1911.T", "住友林業", "【監視】住宅・資源インフラ", 0, 0.0],
    ["5805.T", "ＳＷＣＣ", "【監視】電力・DCケーブル", 0, 0.0],
]


def normalize_watchlist(raw_list):
  normalized = []
  for item in raw_list:
    if isinstance(item, (list, tuple)):
      if len(item) >= 5:
        c, n, t, s, p = item
        normalized.append([str(c), str(n), str(t), int(s), float(p)])
      elif len(item) >= 3:
        c, n, t = item
        normalized.append([str(c), str(n), str(t), 0, 0.0])
  return normalized



def get_github_api_url(repo):
  domain = ".".join(["api", "github", "com"])
  path = "/".join(["repos", repo, "contents", "watchlist.json"])
  return f"https://{domain}/{path}"


def load_watchlist_from_github():
  try:
    token = st.secrets["GITHUB_TOKEN"].strip()
    repo = st.secrets["GITHUB_REPO"].strip()
    url = get_github_api_url(repo)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    res = requests.get(url, headers=headers, timeout=5)
    if res.status_code == 200:
      content = base64.b64decode(res.json()["content"]).decode("utf-8")
      return normalize_watchlist(json.loads(content))
  except Exception:
    pass
  return normalize_watchlist(INITIAL_WATCHLIST)


def save_watchlist_to_github(new_list):
  try:
    token = st.secrets["GITHUB_TOKEN"].strip()
    repo = st.secrets["GITHUB_REPO"].strip()
    url = get_github_api_url(repo)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    get_res = requests.get(url, headers=headers, timeout=5)
    sha = get_res.json().get("sha") if get_res.status_code == 200 else None

    json_str = json.dumps(new_list, ensure_ascii=False, indent=2)
    b64_content = base64.b64encode(json_str.encode("utf-8")).decode("utf-8")
    payload = {
        "message": "Update portfolio watchlist via MyStockChecker Pro",
        "content": b64_content,
    }
    if sha:
      payload["sha"] = sha
    put_res = requests.put(url, headers=headers, json=payload, timeout=8)
    if put_res.status_code in (200, 201):
      return True
    else:
      st.error(
          f"GitHubエラー ({put_res.status_code}):"
          f" {put_res.json().get('message')}"
      )
      return False
  except Exception as e:
    st.error(f"通信エラー: {e}")
    return False


if "watchlist" not in st.session_state:
  st.session_state.watchlist = load_watchlist_from_github()


# ====================================================
# 3. テクニカル＆ポートフォリオ分析関数
# ====================================================
def calc_rsi(series, period=14):
  delta = series.diff()
  gain = delta.clip(lower=0)
  loss = -delta.clip(upper=0)
  avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
  avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
  rs = avg_gain / avg_loss.replace(0, np.nan)
  rsi = 100 - (100 / (1 + rs))
  return rsi.fillna(50.0)


def calc_range_pct(series, current_val):
  s_min = float(series.min())
  s_max = float(series.max())
  if s_max <= s_min:
    return 50.0
  return ((current_val - s_min) / (s_max - s_min)) * 100.0


def calc_next_ex_div_info(divs_series, now_norm):
  """過去配当実績から次回の権利落ち予定月と残り日数を推定"""
  if divs_series.empty:
    return "配当なし", 999
  ex_months = sorted(list(set(divs_series.index.month)))
  cur_y = now_norm.year
  cur_m = now_norm.month
  candidates = []
  for y in [cur_y, cur_y + 1]:
    for m in ex_months:
      # 日本株の権利落ち日は通常その月の月末営業日の1営業日前（28日前後を目安）
      last_day = pd.Timestamp(year=y, month=m, day=28)
      if last_day >= now_norm:
        candidates.append(last_day)
  if not candidates:
    return "予定不明", 999
  next_dt = min(candidates)
  days_left = (next_dt - now_norm).days
  if days_left <= 15:
    label = f"⏰ 権利直前（約{days_left}日後・{next_dt.month}月末）"
  elif days_left <= 45:
    label = f"📅 権利接近（約{days_left}日後・{next_dt.month}月末）"
  else:
    label = f"🗓️ 次回{next_dt.month}月末（約{days_left}日後）"
  return label, days_left


def analyze_mtf_stock(item):
  code, stock_name, tag, shares, avg_cost = item
  now_norm = pd.Timestamp.now().normalize()
  dt_5y = now_norm - pd.DateOffset(years=5)
  dt_3y = now_norm - pd.DateOffset(years=3)
  dt_1y = now_norm - pd.DateOffset(years=1)
  dt_6m = now_norm - pd.DateOffset(months=6)
  dt_3m = now_norm - pd.DateOffset(months=3)
  dt_1m = now_norm - pd.DateOffset(months=1)

  try:
    time.sleep(0.25)
    ticker = yf.Ticker(code)

    hist = ticker.history(period="6y")
    if hist.empty or len(hist) < 250:
      return None
    hist.index = pd.to_datetime(hist.index).tz_localize(None).normalize()
    hist = hist[~hist.index.duplicated(keep="last")]

    # 【追加】日足データの遅延を防ぐため、直近の5分足・fast_infoから最新株価を取得して反映
    live_price = None
    price_time_str = ""
    try:
      intraday = ticker.history(period="2d", interval="5m")
      if not intraday.empty:
        live_price = float(intraday["Close"].dropna().iloc[-1])
        last_ts = pd.to_datetime(intraday.index[-1])
        if last_ts.tzinfo is not None:
          last_ts = last_ts.tz_convert("Asia/Tokyo")
        price_time_str = last_ts.strftime("%m/%d %H:%M")
    except Exception:
      pass

    if live_price is None:
      try:
        lp = ticker.fast_info.get("lastPrice")
        if lp and pd.notna(lp):
          live_price = float(lp)
          price_time_str = "最新値"
      except Exception:
        pass

    if live_price is not None and live_price > 0:
      if now_norm in hist.index:
        hist.loc[now_norm, "Close"] = live_price
      else:
        new_row = hist.iloc[[-1]].copy()
        new_row.index = [now_norm]
        new_row["Close"] = live_price
        hist = pd.concat([hist, new_row])
      if not price_time_str:
        price_time_str = hist.index[-1].strftime("%m/%d終値")
    else:
      price_time_str = hist.index[-1].strftime("%m/%d終値")

    df = pd.DataFrame(index=hist.index)
    df["Close"] = hist["Close"]
    df["Volume"] = hist["Volume"]
    df["MA25"] = df["Close"].rolling(25).mean()
    df["MA75"] = df["Close"].rolling(75).mean()
    df["MA200"] = df["Close"].rolling(200).mean()
    df["RSI14"] = calc_rsi(df["Close"], 14)

    divs = ticker.dividends
    df["Dividends"] = 0.0
    annual_div_per_share = 0.0
    ex_div_label = "データなし"
    days_to_ex = 999

    if not divs.empty:
      divs.index = pd.to_datetime(divs.index).tz_localize(None).normalize()
      divs = divs.groupby(divs.index).sum()
      annual_div_per_share = float(divs[divs.index >= dt_1y].sum())
      ex_div_label, days_to_ex = calc_next_ex_div_info(divs, now_norm)
      for d_date, d_amt in divs.items():
        v_dates = df.index[df.index >= d_date]
        if not v_dates.empty:
          df.loc[next(iter(v_dates)), "Dividends"] += float(d_amt)

    df["Trailing_1Y_Div"] = df["Dividends"].rolling("365D").sum()
    df["Div_Yield"] = (df["Trailing_1Y_Div"] / df["Close"]) * 100.0

    df_5y = df[df.index >= dt_5y].copy()
    df_3y = df[df.index >= dt_3y].copy()
    df_1y = df[df.index >= dt_1y].copy()
    df_6m = df[df.index >= dt_6m].copy()
    df_3m = df[df.index >= dt_3m].copy()
    df_1m = df[df.index >= dt_1m].copy()

    if df_3y.empty or df_1m.empty:
      return None

    latest_close = float(df["Close"].iloc[-1])
    latest_yield = float(df["Div_Yield"].iloc[-1])
    latest_rsi = float(df["RSI14"].iloc[-1])
    ma25 = float(df["MA25"].iloc[-1])
    ma200 = float(df["MA200"].iloc[-1])

    yield_pos_5y = calc_range_pct(df_5y["Div_Yield"], latest_yield)
    yield_pos_3y = calc_range_pct(df_3y["Div_Yield"], latest_yield)
    price_pos_5y = calc_range_pct(df_5y["Close"], latest_close)
    price_pos_1y = calc_range_pct(df_1y["Close"], latest_close)
    price_pos_6m = calc_range_pct(df_6m["Close"], latest_close)
    dev_ma200 = ((latest_close - ma200) / ma200) * 100.0 if ma200 > 0 else 0.0
    dev_ma25 = ((latest_close - ma25) / ma25) * 100.0 if ma25 > 0 else 0.0

    first_1m_close = float(df_1m["Close"].head(1).item())
    ret_1m = (
        ((latest_close - first_1m_close) / first_1m_close) * 100.0
        if len(df_1m) >= 2 and first_1m_close > 0
        else 0.0
    )
    min_1m = float(df_1m["Close"].min())
    rebound_from_1m_low = (
        ((latest_close - min_1m) / min_1m) * 100.0 if min_1m > 0 else 0.0
    )
    # ====================================================
    # 4. 買い場・売り場スコア ＋ ポートフォリオ個別アクション判定
    # ====================================================
    b_long = (yield_pos_3y * 0.20) + (yield_pos_5y * 0.15)
    b_mid = ((100.0 - price_pos_1y) * 0.15) + ((100.0 - price_pos_6m) * 0.20)
    b_rsi = min(max(60.0 - latest_rsi, 0.0) / 30.0, 1.0) * 15.0
    b_ma25 = min(max(-dev_ma25, 0.0) / 8.0, 1.0) * 10.0
    b_rebound = 5.0 if (0.5 <= rebound_from_1m_low <= 5.0) else 2.0
    buy_score = round(min(b_long + b_mid + b_rsi + b_ma25 + b_rebound, 100.0), 1)

    # --- 【追加】14日RSIの向き（上昇中/下降中）と予測指値の自動計算 ---
    prev_rsi = (
        float(df["RSI14"].iloc[-2])
        if len(df) >= 2 and pd.notna(df["RSI14"].iloc[-2])
        else latest_rsi
    )
    rsi_diff = latest_rsi - prev_rsi
    if rsi_diff >= 0.8:
      rsi_trend_txt = f"↗️ 上昇中({rsi_diff:+.1f})"
    elif rsi_diff <= -0.8:
      rsi_trend_txt = f"↘️ 下降中({rsi_diff:+.1f})"
    else:
      rsi_trend_txt = f"➡️ 横ばい({rsi_diff:+.1f})"

    # 予測買い指値：RSI下降中なら深く待ち、反転上昇中なら現在値近くに寄せる
    min_3m = float(df_3m["Close"].min()) if not df_3m.empty else latest_close
    if latest_rsi <= 42.0 and rsi_diff >= 0.5:
      # 底打ち反転の初動 → 刺さりやすい浅めの押し目（現在値の約1%下）
      pred_buy_price = max(latest_close * 0.99, min_1m)
    elif rsi_diff < -0.5:
      # まだRSIが下降中 → 落ちるナイフを避けて深めに待つ（現在値の約3%下と1ヶ月安値の低い方）
      pred_buy_price = min(latest_close * 0.97, min_1m * 0.995)
    else:
      # 通常時 → 1ヶ月安値と25日線の間を目安に算出
      base_support = min(latest_close * 0.975, (min_1m + latest_close) / 2.0)
      pred_buy_price = max(base_support, min_3m)

    # 【追加】保有株の場合は「取得単価の -8% 以下」を上限キャップにして浅いナンピンを防ぐ
    if (shares > 0) and (avg_cost > 0):
      nanpin_cap = avg_cost * 0.92
      pred_buy_price = min(pred_buy_price, nanpin_cap)

    # 呼値（株価の刻み）に合わせて1円または0.5円単位に丸める
    if pred_buy_price >= 3000:
      pred_buy_price = round(pred_buy_price / 5.0) * 5.0
    elif pred_buy_price >= 1000:
      pred_buy_price = round(pred_buy_price, 0)
    else:
      pred_buy_price = round(pred_buy_price * 2.0) / 2.0

    # 予測売り指値（直近1年高値と200日線+18%過熱ラインの目安）
    max_1y = float(df_1y["Close"].max()) if not df_1y.empty else latest_close * 1.15
    pred_sell_price = max(max_1y, ma200 * 1.18, latest_close * 1.08)
    if pred_sell_price >= 3000:
      pred_sell_price = round(pred_sell_price / 5.0) * 5.0
    else:
      pred_sell_price = round(pred_sell_price, 0)

    # 予測買い指値で買えた場合の予想配当利回り
    pred_buy_yield = (
        (annual_div_per_share / pred_buy_price) * 100.0
        if pred_buy_price > 0
        else 0.0
    )

    s_long = ((100.0 - yield_pos_3y) * 0.20) + (price_pos_5y * 0.15)
    s_ma200 = min(max(dev_ma200, 0.0) / 25.0, 1.0) * 20.0
    s_mid = (price_pos_6m / 100.0) * 15.0
    s_rsi = min(max(latest_rsi - 55.0, 0.0) / 25.0, 1.0) * 20.0
    s_1m = min(max(ret_1m, 0.0) / 15.0, 1.0) * 10.0
    sell_score = round(min(s_long + s_ma200 + s_mid + s_rsi + s_1m, 100.0), 1)

    # 業種（セクター）取得
    sector_name = "その他"
    try:
      info_d = ticker.info or {}
      sector_name = info_d.get("sector") or "その他"
    except Exception:
      pass

    # 保有株の損益・YOC・配当何年分・買い増しシミュレーション計算
    is_held = (shares > 0) and (avg_cost > 0)
    eval_yen = latest_close * shares if is_held else 0.0
    cost_yen = avg_cost * shares if is_held else 0.0
    pnl_yen = eval_yen - cost_yen if is_held else 0.0
    pnl_pct = ((latest_close - avg_cost) / avg_cost) * 100.0 if is_held else 0.0
    annual_div_yen = annual_div_per_share * shares if is_held else 0.0
    yoc_pct = (annual_div_per_share / avg_cost) * 100.0 if is_held else 0.0

    # 【機能③】配当何年分の含み益か？
    div_years_equiv = (
        round(pnl_yen / annual_div_yen, 1)
        if (is_held and annual_div_yen > 0 and pnl_yen > 0)
        else 0.0
    )

    # 【機能④】100株買い増しシミュレーター
    new_shares_100 = shares + 100
    new_avg_100 = (
        ((cost_yen + (latest_close * 100)) / new_shares_100)
        if is_held
        else latest_close
    )
    new_yoc_100 = (
        (annual_div_per_share / new_avg_100) * 100.0 if new_avg_100 > 0 else 0.0
    )

    # 総合アクション判定（保有株 vs 未保有・待機株で最適判定）
    if is_held:
      if (div_years_equiv >= 10.0 and sell_score >= 60.0) or (
          sell_score >= 72.0 and pnl_pct >= 20.0
      ):
        action_label = f"💰 利益確定好機（配当{div_years_equiv}年分の含み益×過熱）"
      elif pnl_pct <= -8.0 and buy_score >= 68.0:
        action_label = f"🛒 絶好の買い増し好機（{pnl_pct:.1f}%下落×買い場）"
      elif pnl_pct <= -5.0 and buy_score >= 60.0:
        action_label = f"📉 押し目買い増し検討圏（{pnl_pct:.1f}%）"
      elif sell_score >= 65.0:
        action_label = "⚡ 高値圏・一部利確も視野"
      else:
        action_label = "🛡️ 安心ホールド（配当受取継続）"
    else:
      if buy_score >= 70.0 and sell_score <= 35.0:
        action_label = "🔥 新規・絶好の買い場（長期割安×短期押し目）"
      elif buy_score >= 58.0:
        action_label = "📈 新規・買い検討圏（押し目水準）"
      elif sell_score >= 65.0:
        action_label = "⚠️ 高値警戒・新規見送り"
      else:
        action_label = "👀 監視継続（押し目待ち）"

    return {
        "コード": code.replace(".T", ""),
        "銘柄名": stock_name,
        "区分": tag,
        "業種": sector_name,
        "保有株数": shares,
        "取得単価": avg_cost,
        "保有フラグ": is_held,
        "評価額(円)": round(eval_yen, 0),
        "投資元本(円)": round(cost_yen, 0),
        "含み損益(円)": round(pnl_yen, 0),
        "損益率(%)": round(pnl_pct, 1),
        "年間予想配当(円)": round(annual_div_yen, 0),
        "取得利回りYOC(%)": round(yoc_pct, 2),
        "配当換算(年分)": div_years_equiv,
        "新平均単価_100株": round(new_avg_100, 1),
        "新YOC_100株(%)": round(new_yoc_100, 2),
        "権利落ち予定": ex_div_label,
        "総合アクション": action_label,
        "買い場スコア": buy_score,
        "売り場スコア": sell_score,
        "現在株価(円)": round(latest_close, 1),
        "株価時刻": price_time_str,
        "配当利回り(%)": round(latest_yield, 2),
        "3年利回り位置(%)": round(yield_pos_3y, 1),
        "14日RSI": round(latest_rsi, 1),
        "RSIトレンド": rsi_trend_txt,
        "予測買い指値(円)": pred_buy_price,
        "指値時利回り(%)": round(pred_buy_yield, 2),
        "予測売り指値(円)": pred_sell_price,
        "200日線乖離(%)": round(dev_ma200, 1),
        "_dfs": (df_5y, df_3y, df_1y, df_6m, df_3m, df_1m),
    }
  except Exception as e:
    st.warning(f"{stock_name}({code}) スキップ: {e}")
    return None


# ====================================================
# 5. スマホアプリの画面UI（ポートフォリオ司令塔＆4大機能統合）
# ====================================================
st.markdown(
    """
    <style>
    .block-container { padding-top: 2.2rem !important; padding-bottom: 1rem !important; }
    .app-title { font-size: 20px; font-weight: bold; margin-bottom: 2px; }
    .sec-title { font-size: 16px; font-weight: bold; margin-top: 10px; margin-bottom: 6px; border-left: 4px solid #ff4b4b; padding-left: 8px; }
    </style>
    """,
    unsafe_allow_html=True,
)

components.html(
    """
    <script>
    const meta = window.parent.document.querySelector('meta[name="viewport"]');
    if (meta) {
        meta.setAttribute('content', 'width=device-width, initial-scale=1.0, maximum-scale=5.0, user-scalable=yes');
    }
    </script>
    """,
    height=0,
)

st.session_state.selected_chart_code = st.query_params.get("chart", None)

with st.sidebar:
  st.header("⚙️ ポートフォリオ＆監視管理")
  filter_tag = st.selectbox(
      "表示するカテゴリ",
      [
          "すべて表示",
          "保有株のみ（株数>0）",
          "保有・依頼中のみ",
          "レアアースのみ",
          "防衛のみ",
          "監視のみ",
      ],
  )
  sort_mode = st.radio(
      "並べ替え基準",
      [
          "買い場スコア順（押し目・買い増し）",
          "売り場スコア順（利益確定チェック）",
          "含み損益率順（損益チェック）",
      ],
  )
  st.divider()

  st.subheader("➕ 銘柄追加・保有株数／単価登録")
  new_code = st.text_input("証券コード（4桁・例: 6902）", "")
  new_name = st.text_input("銘柄名（空欄なら自動取得）", "")
  new_tag = st.selectbox(
      "区分・カテゴリ",
      [
          "【保有】主力株",
          "【依頼中】買付待機",
          "【レアアース】国策",
          "【防衛】国策",
          "【監視】押し目待ち",
      ],
  )
  col_s1, col_s2 = st.columns(2)
  with col_s1:
    in_shares = st.number_input("保有株数（未保有は0）", min_value=0, step=100, value=0)
  with col_s2:
    in_cost = st.number_input("取得単価（円）", min_value=0.0, step=1.0, value=0.0)

  if st.button("登録・更新して保存", use_container_width=True):
    if new_code.strip():
      c_fmt = (
          new_code.strip() + ".T"
          if not new_code.strip().endswith(".T")
          else new_code.strip()
      )
      with st.spinner("銘柄情報を確認・保存中..."):
        try:
          tk = yf.Ticker(c_fmt)
          hist_check = tk.history(period="5d")
          if hist_check.empty:
            st.error(f"エラー: {c_fmt} は存在しないコードです。")
          else:
            auto_name = new_name.strip()
            if not auto_name:
              info_d = tk.info or {}
              auto_name = (
                  info_d.get("shortName") or info_d.get("longName") or c_fmt
              )
            updated = [
                x for x in st.session_state.watchlist if next(iter(x)) != c_fmt
            ]
            updated.append([c_fmt, auto_name, new_tag, int(in_shares), float(in_cost)])
            if save_watchlist_to_github(updated):
              st.session_state.watchlist = updated
              st.success(f"「{auto_name}」を保存しました！")
            else:
              st.error("保存に失敗しました")
        except Exception as e:
          st.error(f"エラー: {e}")

  st.divider()

  st.subheader("🗑️ 銘柄を削除（自動保存）")
  st.caption("削除したい銘柄にチェックを入れて下のボタンを押してください")
  del_codes = []
  for idx_d, x in enumerate(st.session_state.watchlist):
    if len(x) >= 2:
      it = iter(x)
      c_str = next(it)
      n_str = next(it)
      label_txt = f"{c_str.replace('.T', '')} : {n_str}"
      if st.checkbox(label_txt, key=f"chk_del_{c_str}_{idx_d}"):
        del_codes.append(c_str)

  if st.button("選択した銘柄を削除して保存", use_container_width=True):
    if not del_codes:
      st.warning("削除する銘柄にチェックを入れてください。")
    else:
      updated = [
          x for x in st.session_state.watchlist if next(iter(x)) not in del_codes
      ]
      if save_watchlist_to_github(updated):
        st.session_state.watchlist = updated
        st.success(f"{len(del_codes)}銘柄を削除して保存しました！")
        st.rerun()
      else:
        st.error("削除の保存に失敗しました")

# チャート表示中でないときだけ、上部のタイトル・スキャンボタンを表示する
if st.session_state.selected_chart_code is None:
  st.markdown(
      '<div class="app-title">📈 My株チェッカー Pro（司令塔）</div>',
      unsafe_allow_html=True,
  )
  st.caption("ポートフォリオ損益・YOC・権利落ち・6期間売買タイミング統合診断")

  if st.button(
      "🔍 ポートフォリオ＆6期間一括スキャン",
      type="primary",
      use_container_width=True,
  ):
    target_list = st.session_state.watchlist
    valid_results = []
    progress_bar = st.progress(0)
    status_text = st.empty()

    for idx, item in enumerate(target_list):
      status_text.text(f"分析中 ({idx + 1}/{len(target_list)}): {next(iter(item))}")
      res = analyze_mtf_stock(item)
      if res is not None:
        valid_results.append(res)
      progress_bar.progress((idx + 1) / len(target_list))

    status_text.empty()
    progress_bar.empty()

    if valid_results:
      st.session_state.df_res = pd.DataFrame(valid_results)
    else:
      st.error("データの取得に失敗しました。少し時間をおいて再度お試しください。")

if "df_res" in st.session_state:
  df_all_res = st.session_state.df_res.copy()

  # チャート表示中でないときだけ、全体サマリーとセクター偏りを表示する
  if st.session_state.selected_chart_code is None:
    held_df = df_all_res[df_all_res["保有フラグ"] == True]
    if not held_df.empty:
      tot_eval = float(held_df["評価額(円)"].sum())
      tot_cost = float(held_df["投資元本(円)"].sum())
      tot_pnl = tot_eval - tot_cost
      tot_pnl_pct = (tot_pnl / tot_cost) * 100.0 if tot_cost > 0 else 0.0
      tot_div = float(held_df["年間予想配当(円)"].sum())
      tot_yoc = (tot_div / tot_cost) * 100.0 if tot_cost > 0 else 0.0
      pnl_sign = "+" if tot_pnl >= 0 else ""

      st.markdown(
          f"<div style='background:#eef6ff; border:1px solid #b6d4fe; border-radius:8px; padding:8px 10px; margin-bottom:8px; font-size:12.5px; line-height:1.4;'>"
          f"💼 <b>保有ポートフォリオ全体サマリー（{len(held_df)}銘柄）</b><br>"
          f"評価額: <b>{tot_eval:,.0f}円</b>（元本 {tot_cost:,.0f}円）<br>"
          f"含み損益: <b style='color:{'#198754' if tot_pnl >= 0 else '#dc3545'};'>{pnl_sign}{tot_pnl:,.0f}円（{pnl_sign}{tot_pnl_pct:.1f}%）</b><br>"
          f"年間配当: <b>約{tot_div:,.0f}円</b>（取得YOC: <b>{tot_yoc:.2f}%</b>）"
          f"</div>",
          unsafe_allow_html=True,
      )

      with st.expander("📊 セクター（業種）偏りチェックを見る"):
        sec_grp = (
            held_df.groupby("業種")["評価額(円)"]
            .sum()
            .sort_values(ascending=False)
        )
        for sec_n, sec_v in sec_grp.items():
          ratio = (sec_v / tot_eval) * 100.0 if tot_eval > 0 else 0.0
          warn_txt = " ⚠️集中注意" if ratio >= 30.0 else ""
          st.write(f"・**{sec_n}**: {ratio:.1f}%（{sec_v:,.0f}円）{warn_txt}")

  df_show = df_all_res.copy()
  if filter_tag == "保有株のみ（株数>0）":
    df_show = df_show[df_show["保有フラグ"] == True].reset_index(drop=True)
  elif filter_tag == "保有・依頼中のみ":
    df_show = df_show[
        df_show["区分"].str.contains("保有|依頼中|指値待")
    ].reset_index(drop=True)
  elif filter_tag == "レアアースのみ":
    df_show = df_show[df_show["区分"].str.contains("レアアース")].reset_index(
        drop=True
    )
  elif filter_tag == "防衛のみ":
    df_show = df_show[df_show["区分"].str.contains("防衛")].reset_index(
        drop=True
    )
  elif filter_tag == "監視のみ":
    df_show = df_show[df_show["区分"].str.contains("監視")].reset_index(
        drop=True
    )

  if sort_mode == "売り場スコア順（利益確定チェック）":
    df_show = df_show.sort_values(
        by="売り場スコア", ascending=False
    ).reset_index(drop=True)
  elif sort_mode == "含み損益率順（損益チェック）":
    df_show = df_show.sort_values(
        by="損益率(%)", ascending=False
    ).reset_index(drop=True)
  else:
    df_show = df_show.sort_values(
        by="買い場スコア", ascending=False
    ).reset_index(drop=True)

  if st.session_state.selected_chart_code is not None:
    target_code = st.session_state.selected_chart_code
    matched = df_show[df_show["コード"] == target_code]
    if matched.empty:
      if "chart" in st.query_params:
        del st.query_params["chart"]
      st.session_state.selected_chart_code = None
      st.rerun()

    row_data = matched.head(1).squeeze()


    # チケットの上枠線＋上の余白（＋α）を画面最上部に表示するための透明アンカー
    st.markdown(
        '<div id="top-anchor" style="height: 55px; margin-top: -35px;"></div>',
        unsafe_allow_html=True,
    )
    components.html(
        f"""
        <script>
        // run: {target_code}_{time.time()}
        setTimeout(function() {{
            try {{
                const doc = window.parent.document;
                const anchor = doc.getElementById('top-anchor');
                if (anchor) {{
                    anchor.scrollIntoView({{ behavior: 'instant', block: 'start' }});
                }}
            }} catch(e) {{}}
        }}, 150);
        </script>
        """,
        height=0,
    )

    with st.container(border=True):
        
      st.markdown(
          f"**[{row_data['コード']}] {row_data['銘柄名']}**  \n"
          f"<span style='font-size:12px; color:#555;'>{row_data['区分']} ｜ {row_data['権利落ち予定']}</span>  \n"
          f"<span style='font-size:13px; font-weight:bold; color:#b02a37;'>{row_data['総合アクション']}</span>  \n"
          f"<span style='font-size:12.5px;'>買い場: <b>{row_data['買い場スコア']}点</b> ／ 売り場: <b>{row_data['売り場スコア']}点</b></span>  \n"
          f"<span style='font-size:12.5px;'>現在値: <b>{row_data['現在株価(円)']}円</b>（利回り <b>{row_data['配当利回り(%)']}%</b>）</span>",
          unsafe_allow_html=True,
      )

    dfs = row_data["_dfs"]
    # 【追加】好きな株数（100〜1,000株）の買い増しシミュレーター（キーボードなし）
    with st.expander("💡 買い増し（ナンピン）株数シミュレーター", expanded=True):
      add_shares = st.slider(
          "追加購入する株数（100株単位）",
          min_value=100,
          max_value=1000,
          value=100,
          step=100,
          key=f"sim_slider_{row_data['コード']}",
      )
      cur_p = float(row_data["現在株価(円)"])
      cur_shares = int(row_data["保有株数"])
      cur_cost = float(row_data["投資元本(円)"])
      cur_div_rate = float(row_data["配当利回り(%)"]) / 100.0
      est_div_per_share = cur_p * cur_div_rate

      add_cost = cur_p * add_shares
      tot_new_shares = cur_shares + add_shares
      new_avg_price = (cur_cost + add_cost) / tot_new_shares
      new_yoc = (est_div_per_share / new_avg_price) * 100.0 if new_avg_price > 0 else 0.0
      new_annual_div = est_div_per_share * tot_new_shares

      st.markdown(
          f"<div style='background:#fff8e6; border-left:3px solid #ffc107; padding:6px 10px; font-size:12.5px; line-height:1.45;'>"
          f"追加資金: <b>{add_cost:,.0f}円</b>（合計保有: <b>{tot_new_shares:,}株</b>）<br>"
          f"新平均取得単価: <b>{new_avg_price:,.1f}円</b>（現在値比 {((cur_p - new_avg_price)/new_avg_price)*100:+.1f}%）<br>"
          f"新取得利回り(YOC): <b>{new_yoc:.2f}%</b>（年間予想配当 約<b>{new_annual_div:,.0f}円</b>）"
          f"</div>",
          unsafe_allow_html=True,
      )

    if st.button(
        "⬅️ 売買タイミング一覧に戻る",
        key="back_middle",
        use_container_width=True,
    ):
      if "chart" in st.query_params:
        del st.query_params["chart"]
      st.session_state.selected_chart_code = None
      st.rerun()

    dfs = row_data["_dfs"]
    titles = ["5年", "3年", "1年", "6ヶ月", "3ヶ月", "1ヶ月"]

    for idx, (sub_df, t_str) in enumerate(zip(dfs, titles)):
      # 上段（株価: 高さ比率2.5）と下段（RSI・出来高: 高さ比率1.1）を2段で作成
      fig, (ax, ax_rsi) = plt.subplots(
          2,
          1,
          figsize=(6, 3.6),
          sharex=True,
          gridspec_kw={"height_ratios": [2.5, 1.1], "hspace": 0.08},
      )

      # --- 上段：株価と移動平均線 ---
      ax.plot(
          sub_df.index,
          sub_df["Close"],
          color="#1f77b4",
          linewidth=1.8,
          label="Close",
      )
      if idx <= 2:
        ax.plot(
            sub_df.index,
            sub_df["MA200"],
            color="#d62728",
            linestyle="--",
            linewidth=1.2,
            label="MA200",
        )
        ax.plot(
            sub_df.index,
            sub_df["MA75"],
            color="#ff7f0e",
            linestyle=":",
            linewidth=1.2,
            label="MA75",
        )
      else:
        ax.plot(
            sub_df.index,
            sub_df["MA25"],
            color="#2ca02c",
            linestyle="--",
            linewidth=1.3,
            label="MA25",
        )

      # 【改善】過去の「下降→上昇（V字の谷）」と「上昇→下降（逆V字の山）」の転換点を自動検出
      trend_label_suffix = ""
      n_len = len(sub_df)
      if n_len >= 20:
        closes = sub_df["Close"].values
        # 期間の長さに応じて「山・谷」とみなす前後の幅（ウィンドウ）を自動調整
        win = max(5, n_len // 14)
        # 直近の未確定領域（末尾win日分）は除外して、過去の確定した転換点だけを探す
        search_end = n_len - win

        valleys = []  # 下降→上昇に反転した「谷（サポート）」
        peaks = []    # 上昇→下降に反転した「山（レジスタンス）」

        for i in range(win, search_end):
          window_slice = closes[i - win : i + win + 1]
          c_val = float(closes[i])
          if c_val == float(np.min(window_slice)):
            # 同じ価格帯（2%以内）の重複を除外して登録
            if not any(abs(c_val - v) / v < 0.02 for v in valleys):
              valleys.append(c_val)
          elif c_val == float(np.max(window_slice)):
            if not any(abs(c_val - p) / p < 0.02 for p in peaks):
              peaks.append(c_val)

        cur_p_chart = float(closes[-1])

        # 1. 現在株価より「下」にある最も近い「過去のV字反転（谷）」を第1反転目安線として描画
        below_valleys = sorted([v for v in valleys if v < cur_p_chart * 0.995], reverse=True)
        if below_valleys:
          sup_1 = round(below_valleys[0], 1)
          ax.axhline(
              sup_1,
              color="#e83e8c",
              linestyle="-.",
              linewidth=1.3,
              label=f"過去反転底({sup_1}円)",
          )
          trend_label_suffix = f" ｜ 下値反転底: {sup_1}円"

          # さらに下にもう1つ重要な谷があれば薄く表示
          if len(below_valleys) >= 2:
            sup_2 = round(below_valleys[1], 1)
            ax.axhline(
                sup_2,
                color="#e83e8c",
                linestyle=":",
                linewidth=1.0,
                alpha=0.7,
                label=f"第2反転底({sup_2}円)",
            )

        # 2. 現在株価より「上」にある最も近い「過去の逆V字反転（山）」を上値抵抗線として描画
        above_peaks = sorted([p for p in peaks if p > cur_p_chart * 1.005])
        if above_peaks:
          res_1 = round(above_peaks[0], 1)
          ax.axhline(
              res_1,
              color="#17a2b8",
              linestyle="--",
              linewidth=1.1,
              alpha=0.85,
              label=f"上値抵抗山({res_1}円)",
          )

      ax.set_title(f"{t_str}{trend_label_suffix}", fontsize=11, fontweight="bold")
      ax.grid(True, linestyle=":", alpha=0.6)
      ax.legend(loc="upper left", fontsize=7.5)
      ax.tick_params(axis="y", labelsize=9)

      # --- 下段：14日RSI推移 ＋ 出来高（薄い棒グラフ背景） ---
      ax_vol = ax_rsi.twinx()
      vol_series = sub_df["Volume"] if "Volume" in sub_df.columns else pd.Series(0, index=sub_df.index)
      ax_vol.bar(
          sub_df.index,
          vol_series,
          color="#888888",
          alpha=0.22,
          width=1.0 if idx >= 3 else 2.5,
      )
      max_vol = float(vol_series.max()) if not vol_series.empty else 0.0
      ax_vol.set_ylim(0, max_vol * 1.35 if max_vol > 0 else 1.0)
      ax_vol.set_yticks([])

      ax_rsi.set_zorder(ax_vol.get_zorder() + 1)
      ax_rsi.patch.set_visible(False)

      ax_rsi.plot(
          sub_df.index,
          sub_df["RSI14"],
          color="#9467bd",
          linewidth=1.5,
          label="RSI(14)",
      )
      ax_rsi.axhline(70, color="#d62728", linestyle="--", linewidth=0.9, alpha=0.8)
      ax_rsi.axhline(30, color="#2ca02c", linestyle="--", linewidth=0.9, alpha=0.8)
      ax_rsi.fill_between(sub_df.index, 30, 70, color="#9467bd", alpha=0.06)
      ax_rsi.set_ylim(0, 100)
      ax_rsi.set_yticks([30, 70])
      ax_rsi.set_ylabel("RSI/出来高", fontsize=8, color="#555")
      ax_rsi.grid(True, linestyle=":", alpha=0.6)
      ax_rsi.xaxis.set_major_formatter(mdates.DateFormatter("%y/%m"))
      ax_rsi.tick_params(axis="x", rotation=20, labelsize=9)
      ax_rsi.tick_params(axis="y", labelsize=8)

      plt.tight_layout()
      st.pyplot(fig, use_container_width=True)
      plt.close(fig)

    if st.button(
        "⬅️ 売買タイミング一覧に戻る（下部）",
        key="back_bottom",
        use_container_width=True,
    ):
      if "chart" in st.query_params:
        del st.query_params["chart"]
      st.session_state.selected_chart_code = None
      st.rerun()

  else:

    # 【追加】いつでもワンタップで確認できる3大指標の売買目安ガイド（仕組み解説つき）
    with st.expander("📖 3大指標（3年位置・RSI・200日線）の見方・売買目安", expanded=False):
      st.markdown(
          """
          **① 3年位置（超長期・3年配当利回りレンジ）**
          - **仕組み：** 過去3年間の配当利回りの「最低値（0%）」〜「最高値（100%）」の中で、今どのくらい高い利回り水準（＝割安圏）にいるかを示します。
          - **買い場目安：70%〜100%**（過去3年でトップクラスの高利回り・割安底値圏）
          - **売り場目安：0%〜20%**（利回りが下がりきった割高天井圏）

          **② RSI（14日・短期の売られすぎ／買われすぎ）**
          - **仕組み：** 直近14営業日（約3週間）の値上がり幅と値下がり幅の比率から、短期的な「買われすぎ・売られすぎ」を0〜100%で示します。
          - **買い場目安：30〜40以下**（短期的に売られすぎ。押し目買い好機）
          - **売り場目安：70〜80以上**（短期的に買われすぎ過熱。一部利確検討）

          **③ 200日線乖離率（中期・約1年平均線からの離れ具合）**
          - **仕組み：** 過去200営業日（約1年）の平均株価から、現在の株価が何%上（＋）または下（−）に離れているかを示します。
          - **買い場目安：0%〜-10%以下**（1年平均以下まで調整した健全な押し目）
          - **売り場目安：+15%〜+25%以上**（平均から上へ離れすぎた急騰・調整警戒）

          ---
          **💡 1秒判断のコツ**
          - **黄金の買い場：** `3年位置 70%以上` × (`RSI 40以下` または `200日線マイナス`)
          - **利益確定の警戒：** `3年位置 20%以下` × `RSI 70以上` × `200日線 +20%以上`
          """
      )


    st.markdown(
        f'<div class="sec-title">📊 ポートフォリオ＆監視一覧（全{len(df_show)}銘柄）</div>',
        unsafe_allow_html=True,
    )


    # カード描画用の共通関数（順位表示なし・スッキリデザイン）
    def render_stock_cards(target_df, tab_prefix):
      if target_df.empty:
        st.info("該当する銘柄はありません。")
        return
      for idx, row in target_df.iterrows():
        with st.container(border=True):
          p_time = row.get("株価時刻", "")
          time_badge = f" <span style='font-size:11px; color:#666;'>({p_time})</span>" if p_time else ""
          st.markdown(
              f"**[{row['コード']}] {row['銘柄名']}**  \n"
              f"<span style='font-size:12px; color:#555;'>{row['区分']} ｜ {row['権利落ち予定']}</span>  \n"
              f"<span style='font-size:13px; font-weight:bold; color:#b02a37;'>{row['総合アクション']}</span>  \n"
              f"<span style='font-size:12.5px;'>買い場: <b>{row['買い場スコア']}点</b> ／ 売り場: <b>{row['売り場スコア']}点</b></span>  \n"
              f"<span style='font-size:12.5px;'>現在値: <b>{row['現在株価(円)']}円</b>{time_badge}（利回り <b>{row['配当利回り(%)']}%</b>）</span>  \n"
              f"<span style='font-size:12px; color:#333;'>3年位置: {row['3年利回り位置(%)']}% ／ RSI: {row['14日RSI']}{row['RSIトレンド']} ／ 200日線: {row['200日線乖離(%)']}%</span>  \n"
              f"<span style='font-size:12.5px; color:#0d6efd;'>🎯 <b>買い目安: {row['予測買い指値(円)']}円</b>（{row['指値時利回り(%)']}%） ／ 売り目安: {row['予測売り指値(円)']}円</span>",
              unsafe_allow_html=True,
          )

          if row["保有フラグ"]:
            p_sign = "+" if row["含み損益(円)"] >= 0 else ""
            p_col = "#198754" if row["含み損益(円)"] >= 0 else "#dc3545"
            div_eq_txt = (
                f"（配当<b>{row['配当換算(年分)']}年分</b>）"
                if row["配当換算(年分)"] > 0
                else ""
            )
            st.markdown(
                f"<div style='background:#eef8f2; border-left:3px solid #198754; padding:4px 8px; margin-top:4px; font-size:12px; line-height:1.35;'>"
                f"保有: <b>{int(row['保有株数'])}株</b>（取得 {row['取得単価']}円 ／ <b>YOC {row['取得利回りYOC(%)']}%</b>）<br>"
                f"損益: <b style='color:{p_col};'>{p_sign}{row['含み損益(円)']:,.0f}円（{p_sign}{row['損益率(%)']}%）</b>{div_eq_txt}"
                f"</div>"
                f"<div style='background:#fff8e6; border-left:3px solid #ffc107; padding:4px 8px; margin-top:3px; margin-bottom:4px; font-size:12px; line-height:1.35;'>"
                f"💡 +100株試算: 平均 <b>{row['新平均単価_100株']}円</b> ／ 新YOC <b>{row['新YOC_100株(%)']}%</b>"
                f"</div>",
                unsafe_allow_html=True,
            )

        if st.button(
            f"📉 {row['銘柄名']} の6期間チャート",
            key=f"btn_{tab_prefix}_{row['コード']}_{idx}",
            use_container_width=True,
        ):
          st.query_params["chart"] = row["コード"]
          st.session_state.selected_chart_code = row["コード"]
          st.rerun()

    # 3つのカテゴリに自動分類
    df_held_tab = df_show[df_show["保有フラグ"] == True].reset_index(drop=True)
    df_order_tab = df_show[
        (df_show["保有フラグ"] == False)
        & (df_show["区分"].str.contains("依頼中|指値"))
    ].reset_index(drop=True)
    df_watch_tab = df_show[
        (df_show["保有フラグ"] == False)
        & (~df_show["区分"].str.contains("依頼中|指値"))
    ].reset_index(drop=True)

    tab1, tab2, tab3, tab4 = st.tabs([
        f"💼 保有 ({len(df_held_tab)})",
        f"⏳ 指値待 ({len(df_order_tab)})",
        f"👀 監視 ({len(df_watch_tab)})",
        "📋 一覧表",
    ])

    with tab1:
      render_stock_cards(df_held_tab, "held")

    with tab2:
      render_stock_cards(df_order_tab, "order")

    with tab3:
      render_stock_cards(df_watch_tab, "watch")

    with tab4:
      display_cols = [
          "コード",
          "銘柄名",
          "保有株数",
          "取得単価",
          "損益率(%)",
          "取得利回りYOC(%)",
          "買い場スコア",
          "売り場スコア",
          "現在株価(円)",
          "配当利回り(%)",
          "権利落ち予定",
          "総合アクション",
      ]
      st.dataframe(
          df_show[display_cols], use_container_width=True, hide_index=True
      )
