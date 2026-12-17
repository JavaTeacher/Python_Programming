# AI + DB + Web 연동 프로젝트 실습 : 급식 리뷰 분석 (Gradio 버전)
# - 나이스 급식 API 조회 -> 리뷰 작성 -> AI가 긍정 / 부정 분류 -> DB 리뷰 저장 -> DB 리뷰 검색
# - Streamlit 으로 작성한 app.py 를 Gradio 로 변환한 버전
# - 실행 : python app_gradio.py

# ===========================================================
#  [모듈 구성]
#  - app_gradio.py : 메인 모듈 (웹 화면)
#  - meal_api.py : Open API 호출
#  - meal_db.py : 급식 DB 처리
#  - review_ai.py : 리뷰 긍정/부정 분류
#  - review_db.py : 리뷰 DB 처리
# ===========================================================

import gradio as gr
import pandas as pd
from datetime import date

import meal_db
import review_ai, review_db
from meal_api import get_food_info

MEAL_COLUMNS = ["일자", "구분", "메뉴", "칼로리"]
REVIEW_COLUMNS = ["번호", "일자", "리뷰", "분류", "확률", "작성시각"]

# DB 초기화 (Gradio 는 스크립트가 재실행되지 않으므로 시작할 때 한 번만 실행)
meal_db.init_db()
review_db.init_db()


# ===========================================================
#  공통 함수
# ===========================================================

def to_ymd(value):
    """날짜 입력값('2026-11-27' 또는 '2026-11-27 00:00:00')을 '20261127' 로 변환"""
    return str(value)[:10].replace("-", "")


def load_review_table(ymd, search_label):
    """DB 에서 리뷰를 조회해 DataFrame 으로 돌려줌"""
    if not ymd:
        return pd.DataFrame(columns=REVIEW_COLUMNS)

    review_rows = review_db.load_reviews(
        ymd,
        label=None if search_label == "전체" else search_label
    )
    return pd.DataFrame(review_rows, columns=REVIEW_COLUMNS)


# ===========================================================
#  1. 급식 조회
#  - [급식 조회하기] 클릭 : DB 조회 -> 없으면 API 호출 후 DB 저장
#  - 조회한 일자는 gr.State 에 기억 (Streamlit 의 session_state 역할)
#  - 급식이 있으면 리뷰 작성 / 검색 영역을 보여줌
# ===========================================================

def search_meal(selected, search_label):
    try:
        ymd = to_ymd(selected)

        # DB에 없는 경우 API 호출 후 DB 저장
        if not meal_db.load_meals(ymd):
            api_rows = get_food_info(ymd)

            if api_rows:
                meal_db.save_meal(api_rows)
                print(f"{ymd} 급식 {len(api_rows)}건을 DB에 저장했습니다.")

        # 급식 정보 조회
        rows = meal_db.load_meals(ymd)

        if not rows:
            return (
                ymd,
                "ℹ️ 해당 일자의 급식 정보가 없습니다.",
                gr.update(value=None, visible=False),
                gr.update(visible=False),
                pd.DataFrame(columns=REVIEW_COLUMNS),
                "",
            )

        return (
            ymd,
            "",
            gr.update(value=pd.DataFrame(rows, columns=MEAL_COLUMNS), visible=True),
            gr.update(visible=True),
            load_review_table(ymd, search_label),
            "",
        )

    except Exception as e:
        print(f"에러 메시지: {e}")
        raise gr.Error("실행 중 오류가 발생했습니다.")


# ===========================================================
#  2. 리뷰 작성
#
#  [저장 버튼 클릭]
#  1) AI 가 긍정 / 부정과 확률을 계산
#  2) 리뷰, 분류, 확률을 DB에 저장
#  3) 입력창을 비우고 리뷰 표를 새로 고침
# ===========================================================

def save_review(ymd, content, search_label):
    try:
        content = (content or "").strip()

        if not content:
            return "⚠️ 리뷰 내용을 입력해 주세요.", gr.update(), gr.update()

        label, score = review_ai.classify(content)

        # 리뷰 저장
        review_db.save_review(ymd, content, label, score)

        return (
            f"✅ 저장했습니다. AI 분류 : {label} ({score:.0%})",
            "",                                       # 입력창 비우기
            load_review_table(ymd, search_label),
        )

    except Exception as e:
        print(f"에러 메시지: {e}")
        raise gr.Error("실행 중 오류가 발생했습니다.")


# ===========================================================
#  3. 리뷰 검색
#  - 분류(전체 / 긍정 / 부정)를 바꾸면 DB 에서 다시 검색
# ===========================================================

def search_review(ymd, search_label):
    try:
        return load_review_table(ymd, search_label)

    except Exception as e:
        print(f"에러 메시지: {e}")
        raise gr.Error("실행 중 오류가 발생했습니다.")


# ===========================================================
#  화면 구성
# ===========================================================

with gr.Blocks(title="급식 조회 + 리뷰 분석 앱") as demo:
    gr.Markdown("# 🍚 급식 조회 + 리뷰 분석 앱")

    ymd_state = gr.State(None)      # 조회한 일자 (YYYYMMDD)

    # ---------- 1. 급식 조회 ----------
    gr.Markdown("## 1. 급식 조회")
    selected = gr.DateTime(
        label="조회일자",
        value=date.today().isoformat(),
        include_time=False,
        type="string",
    )
    meal_btn = gr.Button("급식 조회하기")
    meal_msg = gr.Markdown()
    meal_table = gr.Dataframe(
        headers=MEAL_COLUMNS,
        interactive=False,
        wrap=True,
        visible=False,
    )

    # 급식이 조회된 경우에만 보이는 영역 (리뷰 작성 + 리뷰 검색)
    with gr.Column(visible=False) as review_area:
        # ---------- 2. 리뷰 작성 ----------
        gr.Markdown("## 2. 리뷰 작성")
        content = gr.Textbox(
            label="오늘 급식은 어땠나요?",
            placeholder="예) 돈가스가 바삭하고 맛있었어요",
        )
        save_btn = gr.Button("저장")
        status = gr.Markdown()

        # ---------- 3. 리뷰 검색 ----------
        gr.Markdown("## 3. 리뷰 검색")
        search_label = gr.Radio(["전체", "긍정", "부정"], value="전체", label="분류")
        review_table = gr.Dataframe(
            headers=REVIEW_COLUMNS,
            interactive=False,
            wrap=True,
        )

    # ---------- 이벤트 연결 ----------
    meal_btn.click(
        search_meal,
        inputs=[selected, search_label],
        outputs=[ymd_state, meal_msg, meal_table, review_area, review_table, status],
    )

    # 저장 버튼 클릭 또는 입력창에서 Enter
    save_inputs = [ymd_state, content, search_label]
    save_outputs = [status, content, review_table]
    save_btn.click(save_review, inputs=save_inputs, outputs=save_outputs)
    content.submit(save_review, inputs=save_inputs, outputs=save_outputs)

    search_label.change(
        search_review,
        inputs=[ymd_state, search_label],
        outputs=review_table,
    )


if __name__ == "__main__":
    demo.launch()
