import json
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta

import altair as alt
import pandas as pd
import streamlit as st
from google_play_scraper import Sort, app as gp_app, reviews, search

import re
from collections import Counter

st.set_page_config(
    page_title="안드로이드, iOS 스토어 리뷰 크롤러",
    page_icon="📊",
    layout="wide",
)

# 구글 머티리얼 디자인 3(M3) 스타일 커스텀 CSS
st.markdown(
    """
    <style>
    /* OS별 기본 한글 폰트 스택 및 전체 배경 */
    html, body, [class*="css"], .stApp {
        font-family: "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", -apple-system, BlinkMacSystemFont, sans-serif !important;
        background-color: #F8FAFC;
        color: #0F172A;
    }
    /* 상단 헤더 카드 (소프트 라운딩 + 쿨그레이 보더) */
    .ts-header-card {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 16px;
        padding: 24px 28px;
        margin-bottom: 24px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }
    .ts-chip-row {
        display: flex;
        gap: 8px;
        flex-wrap: wrap;
        margin-bottom: 12px;
    }
    .ts-chip {
        background-color: #EFF6FF;
        color: #2563EB;
        border: 1px solid #DBEAFE;
        font-size: 12px;
        font-weight: 600;
        padding: 4px 12px;
        border-radius: 999px;
        letter-spacing: -0.2px;
    }
    .ts-title {
        color: #0F172A;
        font-size: 26px;
        font-weight: 700;
        margin: 0 0 8px 0;
        letter-spacing: -0.5px;
    }
    .ts-subtitle {
        color: #64748B;
        font-size: 14px;
        line-height: 1.5;
        margin: 0;
    }
    /* 고도화된 4단 KPI 카드 스타일 */
    .kpi-card {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 14px;
        padding: 18px 20px;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    }
    .kpi-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 8px;
    }
    .kpi-label {
        color: #64748B;
        font-size: 13px;
        font-weight: 600;
    }
    .kpi-badge {
        font-size: 11px;
        font-weight: 600;
        padding: 2px 8px;
        border-radius: 999px;
    }
    .badge-blue { background-color: #EFF6FF; color: #2563EB; }
    .badge-mint { background-color: #ECFDF5; color: #059669; }
    .badge-coral { background-color: #FEF2F2; color: #DC2626; }
    .badge-slate { background-color: #F1F5F9; color: #475569; }
    .kpi-value {
        color: #0F172A;
        font-size: 28px;
        font-weight: 700;
        letter-spacing: -0.5px;
        margin-bottom: 6px;
    }
    .kpi-desc {
        color: #64748B;
        font-size: 12px;
    }
    /* 빈 상태(Empty State) 안내 카드 */
    .empty-card {
        background-color: #FFFFFF;
        border: 1px dashed #CBD5E1;
        border-radius: 16px;
        padding: 56px 24px;
        text-align: center;
        margin-top: 12px;
    }
    .empty-title {
        color: #0F172A;
        font-size: 18px;
        font-weight: 700;
        margin-bottom: 8px;
    }
    .empty-desc {
        color: #64748B;
        font-size: 14px;
        line-height: 1.6;
        margin: 0;
    }
    /* 버튼 트러스트 블루 및 라운딩 통일 */
    button[kind="primary"] {
        background-color: #2563EB !important;
        border-color: #2563EB !important;
        border-radius: 12px !important;
        font-weight: 600 !important;
    }
    button[kind="primary"]:hover {
        background-color: #1D4ED8 !important;
        border-color: #1D4ED8 !important;
    }
    button[kind="secondary"] {
        border-radius: 12px !important;
        border-color: #E2E8F0 !important;
    }
    </style>

    <div class="ts-header-card">
        <div class="ts-chip-row">
            <span class="ts-chip">Android + iOS</span>
            <span class="ts-chip">최신순 + 정확도순 교차 소팅</span>
            <span class="ts-chip">KR 스토어 전용</span>
        </div>
        <h1 class="ts-title">안드로이드, iOS 스토어 리뷰 크롤러</h1>
        <p class="ts-subtitle">
            최신순과 정확도순 소팅을 결합해 국내 양대 OS 스토어의 사용자 리뷰를 누락 없이 수집하고,
            감성 분류와 이슈 카테고리 태깅을 거쳐 시각화 리포트 및 CSV, JSON으로 내보냅니다.
        </p>
    </div>
    """,
    unsafe_allow_html=True,
)

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
# ITUNES_HOST = "https://apple.com"
ITUNES_HOST = "itunes" + ".apple.com"


# --- 1. 앱 검색 함수 (1시간 캐싱) ---
@st.cache_data(ttl=3600)
def search_android_store(query: str):
    try:
        res = search(query, lang="ko", country="kr")
        return [
            {"title": r["title"], "id": r["appId"], "dev": r.get("developer", "")}
            for r in res
            if r.get("appId")
        ][:5]
    except Exception:
        return []
@st.cache_data(ttl=3600)
def get_android_app_meta(app_id: str):
    try:
        info = gp_app(app_id, lang="ko", country="kr")
        return {
            "released": info.get("released", ""),      # 예: "2026년 10월 15일" 또는 "Oct 15, 2026"
            "reviews_count": info.get("reviews", 0),   # 실제 작성된 텍스트 리뷰 수
            "score": round(info.get("score") or 0, 1),
        }
    except Exception:
        return None


@st.cache_data(ttl=3600)
def search_ios_store(query: str):
    encoded = urllib.parse.quote(query)
    url = f"https://{ITUNES_HOST}/search?term={encoded}&country=kr&entity=software&limit=5"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            data = json.load(res).get("results", [])
        return [
            {
                "title": r["trackName"],
                "id": str(r["trackId"]),
                "dev": r.get("sellerName", ""),
                "release_date": r.get("releaseDate", "")[:10],
                "rating_count": r.get("userRatingCount", 0),
                "score": round(r.get("averageUserRating", 0), 1),
            }
            for r in data
        ]

        # return [
        #     {"title": r["trackName"], "id": str(r["trackId"]), "dev": r.get("sellerName", "")}
        #     for r in data
        # ]
    except Exception:
        return []
    
@st.cache_data(ttl=3600)
def get_ios_app_meta(app_id: str):
    clean_id = "".join(filter(str.isdigit, str(app_id)))
    if not clean_id:
        return None
    url = f"https://{ITUNES_HOST}/lookup?id={clean_id}&country=kr"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            results = json.load(res).get("results", [])
        if not results:
            return None
        r = results[0]
        return {
            "title": r.get("trackName", ""),
            "release_date": r.get("releaseDate", "")[:10],
            "rating_count": r.get("userRatingCount", 0),
            "score": round(r.get("averageUserRating", 0), 1),
        }
    except Exception:
        return None



# --- 2. 크롤링 및 분석 함수 ---
def crawl_reviews(app_name, gid, aid, start_date, android_count, ios_pages, use_cross_sort, categories_dict):
    rows = []
    start_date_str = str(start_date)

    # [A] Android (Google Play) 수집
    if gid:
        clean_gid = gid.strip()
        android_sorts = [Sort.NEWEST, Sort.MOST_RELEVANT] if use_cross_sort else [Sort.NEWEST]

        for sort_mode in android_sorts:
            try:
                result, _ = reviews(
                    clean_gid, lang="ko", country="kr", sort=sort_mode, count=android_count
                )
            except Exception:
                continue

            for r in result:
                review_date = str(r["at"])[:10]
                if sort_mode == Sort.NEWEST and review_date < start_date_str:
                    break
                if review_date >= start_date_str:
                    rows.append([
                        app_name,
                        "Android",
                        r["reviewId"],
                        review_date,
                        r["score"],
                        (r["content"] or "").strip(),
                    ])

    # [B] iOS (App Store) 수집
    if aid:
        clean_aid = "".join(filter(str.isdigit, str(aid)))
        ios_sorts = ["mostrecent", "mosthelpful"] if use_cross_sort else ["mostrecent"]

        for sort_mode in ios_sorts:
            for page in range(1, ios_pages + 1):
                url = (
                    f"https://{ITUNES_HOST}/kr/rss/customerreviews/"
                    f"page={page}/id={clean_aid}/sortby={sort_mode}/json"
                )
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                try:
                    with urllib.request.urlopen(req, timeout=15) as res:
                        entries = json.load(res).get("feed", {}).get("entry", [])
                except Exception:
                    break

                if not entries:
                    break
                if isinstance(entries, dict):
                    entries = [entries]

                stop_paging = False
                for r in entries:
                    if "im:rating" not in r:
                        continue

                    review_date = r["updated"]["label"][:10]
                    if sort_mode == "mostrecent" and review_date < start_date_str:
                        stop_paging = True
                        break

                    if review_date >= start_date_str:
                        title = r.get("title", {}).get("label", "").strip()
                        content = r.get("content", {}).get("label", "").strip()
                        full_text = f"[{title}] {content}" if title else content

                        rows.append([
                            app_name,
                            "iOS",
                            r["id"]["label"],
                            review_date,
                            int(r["im:rating"]["label"]),
                            full_text,
                        ])

                if stop_paging:
                    break
                time.sleep(0.4)

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows, columns=["앱", "스토어", "id", "날짜", "별점", "원문"])
    df = df.drop_duplicates(["스토어", "id"]).drop(columns="id")
    df = df.sort_values(by="날짜", ascending=False).reset_index(drop=True)

    # 긍정/부정 판별 및 별점 불일치 탐지
    df["긍정부정"] = df["별점"].map(lambda s: "긍정" if s >= 4 else "부정" if s <= 2 else "중립")
    text = df["원문"].fillna("")
    df["별점불일치_의심"] = df["긍정부정"].eq("긍정") & text.str.contains(
        "불편|안 ?[돼되됨]|오류|짜증|못 ?[쓰써]|최악|쓰레기", regex=True
    )

    # 카테고리 태깅
    if categories_dict:
        cats = list(categories_dict.keys())
        for cat_name, pattern in categories_dict.items():
            df[cat_name] = text.str.contains(pattern, case=False, regex=True)
        df["카테고리"] = df[cats].apply(
            lambda r: ", ".join(c for c in cats if r[c]) or "기타", axis=1
        )
        df = df.drop(columns=cats)

    return df


# --- 3. 사이드바: 앱 검색 및 수집 설정 ---
with st.sidebar:
    st.header("1️⃣ 대상 앱 검색")
    keyword = st.text_input("앱 이름 입력", placeholder="예: 네이버지도, 토스, 피클")
    if st.button("양대 OS 스토어에서 앱 찾기", use_container_width=True) and keyword.strip():
        with st.spinner("Android 및 iOS 스토어 검색 중..."):
            st.session_state["android_candidates"] = search_android_store(keyword.strip())
            st.session_state["ios_candidates"] = search_ios_store(keyword.strip())
            st.session_state["searched_keyword"] = keyword.strip()

    searched = "searched_keyword" in st.session_state
    android_candidates = st.session_state.get("android_candidates", [])
    ios_candidates = st.session_state.get("ios_candidates", [])

    # selected_gid = ""
    # selected_aid = ""

    # if android_candidates:
    #     android_options = {f"{c['title']} ({c['dev']})": c["id"] for c in android_candidates}
    #     android_choice = st.selectbox("Android 앱 선택 (Google Play)", ["수집 안 함"] + list(android_options.keys()))
    #     if android_choice != "수집 안 함":
    #         selected_gid = android_options[android_choice]
    #         meta = get_android_app_meta(selected_gid)
    #         if meta:
    #             rel_str = meta["released"]
    #             rev_cnt = meta["reviews_count"]
    #             st.caption(f"출시일: {rel_str or '정보 없음'} | 평점: {meta['score']}점 (리뷰 {rev_cnt:,}건)")

    #             # 출시일 파싱 (한글 '년/월/일' 포맷 대응)
    #             clean_rel = rel_str.replace("년 ", "-").replace("월 ", "-").replace("일", "")
    #             rel_dt = pd.to_datetime(clean_rel, errors="coerce")

    #             is_new = pd.notna(rel_dt) and (pd.Timestamp.today() - rel_dt).days <= 180
    #             if is_new or rev_cnt < 50:
    #                 st.info(
    #                     "Android 신규 등록 또는 초기 단계 앱입니다. "
    #                     "수집 가능한 텍스트 리뷰가 매우 적을 수 있습니다."
    #                 )
    # else:
    #     android_label = (
    #         "Android 검색 결과 없음 (패키지명 직접 입력)"
    #         if searched
    #         else "Android 패키지명 (Google Play ID)"
    #     )
    #     selected_gid = st.text_input(android_label, placeholder="예: com.nhn.android.nmap")

    # if ios_candidates:
    #     ios_options = {f"{c['title']} ({c['dev']})": c["id"] for c in ios_candidates}
    #     ios_choice = st.selectbox("iOS 앱 선택 (App Store)", ["수집 안 함"] + list(ios_options.keys()))
    #     if ios_choice != "수집 안 함":
    #         selected_aid = ios_options[ios_choice]
    #        # 선택된 앱의 메타 정보 조회 및 신규 앱 판별
    #         meta = next((c for c in ios_candidates if c["id"] == selected_aid), None)
    #         if meta and meta.get("release_date"):
    #             rel_dt = date.fromisoformat(meta["release_date"])
    #             days_since_release = (date.today() - rel_dt).days
    #             st.caption(f"출시일: {meta['release_date']} | 평점: {meta['score']}점 ({meta['rating_count']:,}건)")
    #             if days_since_release <= 180 or meta["rating_count"] < 50:
    #                 st.info(
    #                     f"신규 등록 또는 초기 단계 앱입니다(출시 {days_since_release}일 경과). "
    #                     "수집 가능한 리뷰가 매우 적을 수 있습니다."
    #                 )
    # else:
    #     ios_label = (
    #         "iOS 검색 결과 없음 (앱 ID 직접 입력)"
    #         if searched
    #         else "iOS 앱 ID (App Store 숫자 ID)"
    #     )
    #     selected_aid = st.text_input(ios_label, placeholder="예: 6795790129")

    selected_gid = ""
    selected_aid = ""

    # [A] Android 입력 (드롭다운 또는 수동 입력)
    if android_candidates:
        android_options = {f"{c['title']} ({c['dev']})": c["id"] for c in android_candidates}
        android_choice = st.selectbox("Android 앱 선택 (Google Play)", ["수집 안 함"] + list(android_options.keys()))
        if android_choice != "수집 안 함":
            selected_gid = android_options[android_choice]
    else:
        android_label = (
            "Android 검색 결과 없음 (패키지명 직접 입력)"
            if searched
            else "Android 패키지명 (Google Play ID)"
        )
        selected_gid = st.text_input(android_label, placeholder="예: com.nhn.android.nmap").strip()

    # Android 신규 앱 알림 (드롭다운 + 수동 입력 공통 적용)
    if selected_gid:
        meta = get_android_app_meta(selected_gid)
        if meta:
            rel_str = meta["released"]
            rev_cnt = meta["reviews_count"]
            st.caption(f"출시일: {rel_str or '정보 없음'} | 평점: {meta['score']}점 (리뷰 {rev_cnt:,}건)")

            clean_rel = rel_str.replace("년 ", "-").replace("월 ", "-").replace("일", "")
            rel_dt = pd.to_datetime(clean_rel, errors="coerce")
            is_new = pd.notna(rel_dt) and (pd.Timestamp.today() - rel_dt).days <= 180

            if is_new or rev_cnt < 50:
                st.info("Android 신규 등록 또는 초기 단계 앱입니다. 수집 가능한 텍스트 리뷰가 매우 적을 수 있습니다.")
        else:
            st.warning("입력한 패키지명에 해당하는 Android 앱 정보를 찾을 수 없습니다.")

    # [B] iOS 입력 (드롭다운 또는 수동 입력)
    if ios_candidates:
        ios_options = {f"{c['title']} ({c['dev']})": c["id"] for c in ios_candidates}
        ios_choice = st.selectbox("iOS 앱 선택 (App Store)", ["수집 안 함"] + list(ios_options.keys()))
        if ios_choice != "수집 안 함":
            selected_aid = ios_options[ios_choice]
    else:
        ios_label = (
            "iOS 검색 결과 없음 (앱 ID 직접 입력)"
            if searched
            else "iOS 앱 ID (App Store 숫자 ID)"
        )
        selected_aid = st.text_input(ios_label, placeholder="예: 6795790129").strip()

    # iOS 신규 앱 알림 (드롭다운 + 수동 입력 공통 적용)
    if selected_aid:
        # 이미 검색 결과에 정보가 있으면 재사용, 수동 입력이면 Lookup API 호출
        meta = next((c for c in ios_candidates if c["id"] == selected_aid), None) or get_ios_app_meta(selected_aid)
        if meta and meta.get("release_date"):
            rel_dt = date.fromisoformat(meta["release_date"])
            days_since_release = (date.today() - rel_dt).days
            st.caption(f"출시일: {meta['release_date']} | 평점: {meta['score']}점 ({meta['rating_count']:,}건)")

            if days_since_release <= 180 or meta["rating_count"] < 50:
                st.info(
                    f"iOS 신규 등록 또는 초기 단계 앱입니다(출시 {days_since_release}일 경과). "
                    "수집 가능한 리뷰가 매우 적을 수 있습니다."
                )
        elif not ios_candidates:
            st.warning("입력한 앱 ID에 해당하는 iOS 앱 정보를 찾을 수 없습니다.")

    st.divider()
    st.header("2️⃣ 수집 조건 설정")

    # 1) 기간 퀵 프리셋 버튼 (닐슨 #7: 사용 효율성)
    if "preset_days" not in st.session_state:
        st.session_state["preset_days"] = 90

    p1, p2, p3 = st.columns(3)
    if p1.button("3개월(권장)", use_container_width=True):
        st.session_state["preset_days"] = 90
    if p2.button("6개월", use_container_width=True):
        st.session_state["preset_days"] = 180
    if p3.button("1년", use_container_width=True):
        st.session_state["preset_days"] = 365

    start_date = st.date_input(
        "수집 시작일",
        value=date.today() - timedelta(days=st.session_state["preset_days"]),
    )

    # 2) 90일(3개월) 미만 수집 시 경고 및 이중 확인 (닐슨 #5: 오류 예방)
    selected_days = (date.today() - start_date).days
    is_short_period = selected_days < 90
    confirm_short = True

    if is_short_period:
        st.warning(
            f"설정한 수집 기간이 {selected_days}일(3개월 미만)로 짧아 "
            "충분한 리뷰 표본이 모이지 않을 수 있습니다."
        )
        confirm_short = st.checkbox("데이터 부족 가능성을 인지했으며 그래도 진행합니다", value=False)

    # start_date = st.date_input("수집 시작일", value=date.today() - timedelta(days=90))
    use_cross_sort = st.checkbox(
        "정렬 교차 수집 사용 (최신순 + 정확도순)",
        value=True,
        help="Android와 iOS 모두 최신순 외에 정확도순(관련성/유용한 순) 리뷰를 추가로 수집한 뒤 중복을 제거합니다.",
    )
    android_count = st.slider("Android 정렬당 최대 수집 건수", min_value=100, max_value=3000, value=500, step=100)
    ios_pages = st.slider("iOS 정렬당 페이지 수 (1페이지=50건)", min_value=1, max_value=10, value=5)

    with st.expander("카테고리 키워드 규칙 (수정 가능)"):
        default_cats = json.dumps(
            {
                "오류_성능": "오류|에러|버그|튕김|멈춤|먹통|렉|느려|발열|강제|종료",
                "UI_사용성": "UI|UX|화면|버튼|글씨|아이콘|터치|복잡|불편|직관|가독",
                "업데이트_개편": "업데이트|업뎃|개편|롤백|원복|원래대로|이전|버전|바뀌",
                "광고_알림": "광고|팝업|알림|알람",
                "결제_환불": "결제|환불|구독|과금|돈|요금",
            },
            ensure_ascii=False,
            indent=2,
        )
        cat_json_str = st.text_area("JSON 형식 정규식", value=default_cats, height=200)

    run_btn = st.button("🚀 리뷰 크롤링 시작", type="primary", use_container_width=True, disabled=not confirm_short)

# --- 4. 실행 및 결과 출력 ---
if run_btn:
    if not selected_gid and not selected_aid:
        st.error("Android 또는 iOS 앱을 최소 1개 이상 선택하거나 ID를 입력하세요.")
    else:
        try:
            categories_dict = json.loads(cat_json_str) if cat_json_str.strip() else {}
        except json.JSONDecodeError:
            st.error("카테고리 JSON 형식이 올바르지 않습니다.")
            st.stop()

        app_label = st.session_state.get("searched_keyword") or keyword or "대상앱"
        with st.spinner(f"'{app_label}' 리뷰를 수집하고 분석하는 중입니다..."):
            result_df = crawl_reviews(
                app_label,
                selected_gid,
                selected_aid,
                start_date,
                android_count,
                ios_pages,
                use_cross_sort,
                categories_dict,
            )
            st.session_state["result_df"] = result_df
            st.session_state["result_app_name"] = app_label

if "result_df" in st.session_state:
    df = st.session_state["result_df"]
    app_label = st.session_state["result_app_name"]

    if df.empty:
        st.warning("설정한 시작일 이후에 수집된 리뷰가 없습니다. 시작일을 더 과거로 조정해 보세요.")
    else:
        # 요약 지표 카드
        # c1, c2, c3, c4 = st.columns(4)
        # c1.metric("총 수집 리뷰", f"{len(df):,}건")
        # c2.metric("긍정 비율 (4~5점)", f"{(df['긍정부정'] == '긍정').mean() * 100:.1f}%")
        # c3.metric("부정 비율 (1~2점)", f"{(df['긍정부정'] == '부정').mean() * 100:.1f}%")
        # c4.metric("별점 불일치 의심", f"{df['별점불일치_의심'].sum():,}건")

        # 고도화된 4단 KPI 카드
        total_cnt = len(df)
        pos_ratio = (df["긍정부정"] == "긍정").mean() * 100
        neg_ratio = (df["긍정부정"] == "부정").mean() * 100
        mismatch_cnt = int(df["별점불일치_의심"].sum())

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-top">
                        <span class="kpi-label">총 수집 리뷰</span>
                        <span class="kpi-badge badge-blue">중복 제거됨</span>
                    </div>
                    <div class="kpi-value">{total_cnt:,}건</div>
                    <div class="kpi-desc">설정 기간 내 유효 리뷰 합계</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-top">
                        <span class="kpi-label">긍정 비율 (4~5점)</span>
                        <span class="kpi-badge badge-mint">만족 지표</span>
                    </div>
                    <div class="kpi-value">{pos_ratio:.1f}%</div>
                    <div class="kpi-desc">전체 수집 모수 대비 긍정 비중</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c3:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-top">
                        <span class="kpi-label">부정 비율 (1~2점)</span>
                        <span class="kpi-badge badge-coral">개선 필요</span>
                    </div>
                    <div class="kpi-value">{neg_ratio:.1f}%</div>
                    <div class="kpi-desc">전체 수집 모수 대비 부정 비중</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c4:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-top">
                        <span class="kpi-label">별점 불일치 의심</span>
                        <span class="kpi-badge badge-slate">텍스트 탐지</span>
                    </div>
                    <div class="kpi-value">{mismatch_cnt:,}건</div>
                    <div class="kpi-desc">고평점(4~5점) 내 불만 키워드 포함</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)

        # 다운로드 버튼
        dl1, dl2 = st.columns(2)
        csv_data = df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
        json_data = df.to_json(orient="records", force_ascii=False, indent=2).encode("utf-8")

        dl1.download_button(
            label="📥 CSV 다운로드 (엑셀 호환)",
            data=csv_data,
            file_name=f"{app_label}_reviews.csv",
            mime="text/csv",
            use_container_width=True,
        )
        dl2.download_button(
            label="📥 JSON 다운로드",
            data=json_data,
            file_name=f"{app_label}_reviews.json",
            mime="application/json",
            use_container_width=True,
        )

        # 시각화 차트 3종
        st.divider()
        st.subheader("📈 리뷰 데이터 시각 분석")

        st.markdown("**일자별 리뷰 발생 추이 및 감성 분포**")
        daily_df = (
            df.groupby(["날짜", "긍정부정"])
            .size()
            .reset_index(name="리뷰수")
        )
        sentiment_colors = alt.Scale(
            domain=["긍정", "중립", "부정"],
            range=["#34D399", "#FBBF24", "#F87171"],
        )
        trend_chart = (
            alt.Chart(daily_df)
            # .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .mark_bar()
            .encode(
                # x=alt.X("날짜:T", title="작성일", axis=alt.Axis(format="%m-%d")),
                x=alt.X("날짜:O", title="작성일", axis=alt.Axis(labelAngle=-45)),
                y=alt.Y("리뷰수:Q", title="리뷰 건수"),
                color=alt.Color("긍정부정:N", scale=sentiment_colors, title="감성"),
                tooltip=["날짜:O", "긍정부정:N", "리뷰수:Q"],
            )
            .properties(height=260)
            .interactive()
        )
        st.altair_chart(trend_chart, use_container_width=True)

        chart_col1, chart_col2 = st.columns(2)

        with chart_col1:
            st.markdown("**OS 스토어별 별점 분포 (Android vs iOS)**")
            rating_df = (
                df.groupby(["스토어", "별점"])
                .size()
                .reset_index(name="건수")
            )
            os_colors = alt.Scale(
                domain=["Android", "iOS"],
                range=["#2563EB", "#94A3B8"],
            )
            rating_chart = (
                alt.Chart(rating_df)
                .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
                .encode(
                    x=alt.X("별점:O", title="별점 (1~5점)", axis=alt.Axis(labelAngle=0)),
                    y=alt.Y("건수:Q", title="리뷰 건수"),
                    color=alt.Color("스토어:N", scale=os_colors, title="OS 스토어"),
                    xOffset="스토어:N",
                    tooltip=["스토어:N", "별점:O", "건수:Q"],
                )
                .properties(height=280)
            )
            st.altair_chart(rating_chart, use_container_width=True)

        with chart_col2:
            st.markdown("**이슈 카테고리별 언급 건수 (중복 포함)**")
            cat_series = (
                df["카테고리"]
                .str.split(", ")
                .explode()
                .value_counts()
                .reset_index()
            )
            cat_series.columns = ["카테고리", "건수"]
            cat_chart = (
                alt.Chart(cat_series)
                .mark_bar(color="#2563EB", cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
                .encode(
                    x=alt.X("건수:Q", title="언급 건수"),
                    y=alt.Y("카테고리:N", sort="-x", title=""),
                    tooltip=["카테고리:N", "건수:Q"],
                )
                .properties(height=280)
            )
            st.altair_chart(cat_chart, use_container_width=True)

                    # 4. 부정 리뷰 핵심 키워드 Top 10 추출 및 차트
        st.markdown("**부정 및 불만 리뷰 핵심 키워드 Top 10**")
        neg_texts = df.loc[
            (df["긍정부정"] == "부정") | (df["별점불일치_의심"]), "원문"
        ].dropna()

        if neg_texts.empty:
            st.info("분석할 부정 리뷰가 없어 핵심 키워드 차트를 표시하지 않습니다.")
        else:
            stopwords = {
                "너무", "정말", "진짜", "계속", "자꾸", "그냥", "다시", "항상", "제발",
                "왜", "좀", "잘", "더", "안", "못", "다", "수", "것", "거", "게", "이", "그",
                "저", "때", "중", "후", "전", "등", "및", "앱", "어플", "사용", "이용", "기능",
                "하는", "하고", "해서", "하면", "하니", "해도", "되는", "되고", "돼서", "되면",
                "있는", "있고", "있어서", "없음", "없고", "없어서", "같아요", "입니다", "합니다",
            }
            words = []
            for doc in neg_texts:
                # 2글자 이상의 한글/영문 단어 추출 후 조사 일부 정제
                tokens = re.findall(r"[가-힣a-zA-Z]{2,}", doc)
                for tok in tokens:
                    cleaned = re.sub(r"(은|는|이|가|을|를|에|에서|으로|로|와|과|도|만|까지|부터)$", "", tok)
                    if len(cleaned) >= 2 and cleaned.lower() not in stopwords:
                        words.append(cleaned)

            top_keywords = Counter(words).most_common(10)

            if not top_keywords:
                st.info("추출된 유의미한 키워드가 부족합니다.")
            else:
                kw_df = pd.DataFrame(top_keywords, columns=["키워드", "빈도"])
                kw_chart = (
                    alt.Chart(kw_df)
                    .mark_bar(color="#F87171", cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
                    .encode(
                        x=alt.X("빈도:Q", title="언급 횟수"),
                        y=alt.Y("키워드:N", sort="-x", title=""),
                        tooltip=["키워드:N", "빈도:Q"],
                    )
                    .properties(height=300)
                )
                st.altair_chart(kw_chart, use_container_width=True)


        # 수집 결과 테이블
        st.divider()
        st.subheader("수집 결과 미리보기")
        store_filter = st.multiselect(
            "OS 스토어 필터", df["스토어"].unique().tolist(), default=df["스토어"].unique().tolist()
        )
        sent_filter = st.multiselect("감성 필터", ["긍정", "중립", "부정"], default=["긍정", "중립", "부정"])
        filtered = df[df["스토어"].isin(store_filter) & df["긍정부정"].isin(sent_filter)]

        st.dataframe(
            filtered,
            use_container_width=True,
            height=480,
            hide_index=True,
            column_config={
                "앱": st.column_config.TextColumn("앱 이름", width="small"),
                "스토어": st.column_config.TextColumn("OS 스토어", width="small"),
                "날짜": st.column_config.TextColumn("작성일", width="small"),
                "별점": st.column_config.NumberColumn("별점", format="%d ★", width="small"),
                "긍정부정": st.column_config.TextColumn("감성", width="small"),
                "별점불일치_의심": st.column_config.CheckboxColumn("불일치 의심", width="small"),
                "카테고리": st.column_config.TextColumn("이슈 카테고리", width="medium"),
                "원문": st.column_config.TextColumn("리뷰 원문", width="large"),
            },
        )
else:
    st.markdown(
        """
        <div class="empty-card">
            <div class="empty-title">아직 수집된 리뷰 데이터가 없습니다</div>
            <p class="empty-desc">
                좌측 사이드바에서 분석할 앱 이름을 검색하거나 패키지명과 앱 ID를 입력한 뒤<br>
                하단의 <b>리뷰 크롤링 시작</b> 버튼을 눌러 대시보드를 생성하세요.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )