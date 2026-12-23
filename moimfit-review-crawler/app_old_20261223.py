import json
import urllib.parse
import urllib.request
from datetime import date, timedelta

import pandas as pd
import streamlit as st
from google_play_scraper import Sort, reviews, search

st.set_page_config(page_title="앱 스토어 리뷰 크롤러", page_icon="📱", layout="wide")
st.title("📱 스토어 리뷰 범용 크롤러 & 감성 분석기")
st.caption("앱 이름으로 Google Play와 App Store 리뷰를 수집하고 CSV / JSON으로 추출합니다.")


# --- 1. 앱 검색 함수 (결과를 1시간 캐싱해 불필요한 재호출 방지) ---
@st.cache_data(ttl=3600)
def search_google_play(query: str):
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
def search_app_store(query: str):
    encoded = urllib.parse.quote(query)
    url = f"https://itunes.apple.com/search?term={encoded}&country=kr&entity=software&limit=5"
    try:
        with urllib.request.urlopen(url, timeout=10) as res:
            data = json.load(res).get("results", [])
        return [
            {"title": r["trackName"], "id": str(r["trackId"]), "dev": r.get("sellerName", "")}
            for r in data
        ]
    except Exception:
        return []


# --- 2. 크롤링 및 분석 함수 ---
def crawl_reviews(app_name, gid, aid, start_date, gp_count, ios_pages, categories_dict):
    rows = []

    # Google Play 수집
    if gid:
        result, _ = reviews(gid, lang="ko", country="kr", sort=Sort.NEWEST, count=gp_count)
        for r in result:
            rows.append([
                app_name,
                "Google",
                r["reviewId"],
                str(r["at"])[:10],
                r["score"],
                r["content"] or "",
            ])

    # App Store 수집 (RSS는 국가당 최대 10페이지 = 500건 제한)
    if aid:
        for page in range(1, ios_pages + 1):
            url = f"https://itunes.apple.com/kr/rss/customerreviews/page={page}/id={aid}/sortby=mostrecent/json"
            try:
                with urllib.request.urlopen(url, timeout=15) as res:
                    entries = json.load(res)["feed"].get("entry", [])
            except Exception:
                break
            if isinstance(entries, dict):
                entries = [entries]
            for r in entries:
                if "im:rating" in r:
                    rows.append([
                        app_name,
                        "Apple",
                        r["id"]["label"],
                        r["updated"]["label"][:10],
                        int(r["im:rating"]["label"]),
                        r["content"]["label"] or "",
                    ])

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows, columns=["앱", "스토어", "id", "날짜", "별점", "원문"])
    df = df.drop_duplicates(["스토어", "id"]).drop(columns="id")
    df = df[df["날짜"] >= str(start_date)].copy()

    if df.empty:
        return df

    # 긍·부정 판별 및 별점 불일치 탐지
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

    return df.reset_index(drop=True)


# --- 3. 사이드바: 앱 검색 및 수집 설정 ---
with st.sidebar:
    st.header("1️⃣ 대상 앱 검색")
    keyword = st.text_input("앱 이름 입력", placeholder="예: 네이버지도, 토스, 배달의민족")
    if st.button("스토어에서 앱 찾기", use_container_width=True) and keyword.strip():
        with st.spinner("양대 스토어 검색 중..."):
            st.session_state["gp_candidates"] = search_google_play(keyword.strip())
            st.session_state["ios_candidates"] = search_app_store(keyword.strip())
            st.session_state["searched_keyword"] = keyword.strip()

    gp_candidates = st.session_state.get("gp_candidates", [])
    ios_candidates = st.session_state.get("ios_candidates", [])

    selected_gid = ""
    selected_aid = ""

    if gp_candidates:
        gp_options = {f"{c['title']} ({c['dev']})": c["id"] for c in gp_candidates}
        gp_choice = st.selectbox("Google Play 앱 선택", ["수집 안 함"] + list(gp_options.keys()))
        if gp_choice != "수집 안 함":
            selected_gid = gp_options[gp_choice]
    else:
        selected_gid = st.text_input("Google Play 패키지명 (직접 입력)", placeholder="com.nhn.android.nmap")

    if ios_candidates:
        ios_options = {f"{c['title']} ({c['dev']})": c["id"] for c in ios_candidates}
        ios_choice = st.selectbox("App Store 앱 선택", ["수집 안 함"] + list(ios_options.keys()))
        if ios_choice != "수집 안 함":
            selected_aid = ios_options[ios_choice]
    else:
        selected_aid = st.text_input("App Store 앱 ID (직접 입력)", placeholder="311867728")

    st.divider()
    st.header("2️⃣ 수집 조건 설정")
    start_date = st.date_input("수집 시작일", value=date.today() - timedelta(days=90))
    gp_count = st.slider("Google Play 최대 수집 건수", min_value=100, max_value=3000, value=500, step=100)
    ios_pages = st.slider("App Store 페이지 수 (1페이지=50건)", min_value=1, max_value=10, value=5)

    with st.expander("카테고리 키워드 규칙 (수정 가능)"):
        default_cats = json.dumps(
            {
                "오류_성능": "오류|에러|버그|튕|멈[추춰췄]|먹통|렉|느려|발열|강제 ?종료",
                "UI_사용성": "UI|UX|화면|버튼|글씨|아이콘|터치|복잡|불편|직관|가독",
                "업데이트_개편": "업데이트|업뎃|개편|롤백|원복|원래대로|이전 ?버전|바뀌",
                "광고_알림": "광고|팝업|알림|알람",
                "결제_환불": "결제|환불|구독|과금|돈|요금",
            },
            ensure_ascii=False,
            indent=2,
        )
        cat_json_str = st.text_area("JSON 형식 정규식", value=default_cats, height=200)

    run_btn = st.button("🚀 리뷰 크롤링 시작", type="primary", use_container_width=True)

# --- 4. 실행 및 결과 출력 ---
if run_btn:
    if not selected_gid and not selected_aid:
        st.error("Google Play 또는 App Store 앱을 최소 1개 이상 선택하거나 ID를 입력하세요.")
    else:
        try:
            categories_dict = json.loads(cat_json_str) if cat_json_str.strip() else {}
        except json.JSONDecodeError:
            st.error("카테고리 JSON 형식이 올바르지 않습니다.")
            st.stop()

        app_label = st.session_state.get("searched_keyword") or keyword or "대상앱"
        with st.spinner(f"'{app_label}' 리뷰를 수집하고 분석하는 중입니다..."):
            result_df = crawl_reviews(
                app_label, selected_gid, selected_aid, start_date, gp_count, ios_pages, categories_dict
            )
            st.session_state["result_df"] = result_df
            st.session_state["result_app_name"] = app_label

if "result_df" in st.session_state:
    df = st.session_state["result_df"]
    app_label = st.session_state["result_app_name"]

    if df.empty:
        st.warning("설정한 시작일 이후에 수집된 리뷰가 없습니다. 시작일을 더 과거로 조정해 보세요.")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("총 수집 리뷰", f"{len(df):,}건")
        c2.metric("긍정 비율 (4~5점)", f"{(df['긍정부정'] == '긍정').mean() * 100:.1f}%")
        c3.metric("부정 비율 (1~2점)", f"{(df['긍정부정'] == '부정').mean() * 100:.1f}%")
        c4.metric("별점 불일치 의심", f"{df['별점불일치_의심'].sum():,}건")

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

        st.subheader("수집 결과 미리보기")
        store_filter = st.multiselect(
            "스토어 필터", df["스토어"].unique().tolist(), default=df["스토어"].unique().tolist()
        )
        sent_filter = st.multiselect("감성 필터", ["긍정", "중립", "부정"], default=["긍정", "중립", "부정"])
        filtered = df[df["스토어"].isin(store_filter) & df["긍정부정"].isin(sent_filter)]
        st.dataframe(filtered, use_container_width=True, height=450)