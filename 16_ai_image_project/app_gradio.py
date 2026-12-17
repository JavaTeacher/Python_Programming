# AI + DB + Web 연동 프로젝트 실습 : 이미지 파일 분류 (Gradio 버전)
# - 이미지 파일 선택 -> AI가 분류 -> DB에 분류 결과 저장 -> 이미지 검색
# - Streamlit 으로 작성한 app.py 를 Gradio 로 변환한 버전
# - 실행 : python app_gradio.py

# ===========================================================
# [모듈 구성]
# - app_gradio.py : 메인 모듈 (웹 화면)
# - character_ai.py : 이미지 분류 모델
# - character_db.py : 분류 결과 DB 처리
# ===========================================================

import os
from datetime import datetime

import gradio as gr
import pandas as pd
from PIL import Image

import character_ai as ai
import character_db as db

# ===========================================================
#  1. 준비하기
# ===========================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
CAPTURE_DIR = os.path.join(DATA_DIR, "captures")        # 사진 저장 폴더

os.makedirs(CAPTURE_DIR, exist_ok=True)

# DB 초기화 (Gradio 는 스크립트가 재실행되지 않으므로 시작할 때 한 번만 실행)
db.init_db()

characters = {"pororo": "뽀로로", "crong": "크롱", "poby": "포비"}

choices = {"전체": None}
for eng, kor in characters.items():
    choices[kor] = eng

COLUMNS = ["번호", "캐릭터", "확률", "사진"]


# ===========================================================
#  2. 이미지 파일 선택 -> 분류 -> DB 저장
#  - 이미지를 올리면(또는 지우면) 자동으로 분류
#  - 분류 결과는 gr.State 에 기억해 두었다가 [DB 저장하기] 때 사용
# ===========================================================

def classify_image(image):
    try:
        if image is None:
            return "ℹ️ 이미지 파일을 선택하세요.", None, gr.update(visible=False), ""

        label, score = ai.classify(image.convert("RGB"))        # 확률이 가장 높은 결과

        return (
            f"### 분류 결과 : {characters[label]} ({score:.0%})",
            (label, score),
            gr.update(visible=True),
            "",
        )

    except Exception as e:
        print(f"에러 메시지: {e}")
        raise gr.Error("실행 중 오류가 발생했습니다.")


def load_table(choice):
    """DB 에서 인식 기록을 조회해 DataFrame 으로 돌려줌"""
    rows = db.load_detections(name=choices[choice])
    return pd.DataFrame(rows, columns=COLUMNS)


def save_result(image, result, choice):
    try:
        if image is None or result is None:
            return "⚠️ 저장할 이미지가 없습니다.", gr.update(), None, gr.update(visible=False), ""

        label, score = result

        file = f"{label}_{datetime.now():%Y%m%d_%H%M%S}.jpg"
        image.convert("RGB").save(os.path.join(CAPTURE_DIR, file))

        db.save_detection(label, score, file)

        # 표를 새로 고치고, 이전에 선택한 행 / 사진은 지움
        return "✅ 저장했습니다.", load_table(choice), None, gr.update(visible=False), ""

    except Exception as e:
        print(f"에러 메시지: {e}")
        raise gr.Error("실행 중 오류가 발생했습니다.")


# ===========================================================
#  3. 이미지 검색
#  - 분류(전체 / 뽀로로 / 크롱 / 포비)를 고르면 DB 에서 검색해서 분류 결과를 보여줌
#  - 표에서 행을 선택하고 [사진 보기] 를 누르면 사진을 보여줌
# ===========================================================

def search_images(choice):
    try:
        # 분류를 바꾸면 이전에 선택한 행 / 사진은 지움
        return load_table(choice), None, gr.update(visible=False), ""

    except Exception as e:
        print(f"에러 메시지: {e}")
        raise gr.Error("실행 중 오류가 발생했습니다.")


def select_row(evt: gr.SelectData):
    """표에서 선택한 행의 사진 파일명(4번째 열)을 기억"""
    return evt.row_value[3]


def show_photo(file):
    try:
        if not file:
            return "⚠️ 사진을 볼 행을 선택하세요.", gr.update(visible=False)

        path = os.path.join(CAPTURE_DIR, file)
        if not os.path.exists(path):
            return "⚠️ 사진 파일을 찾을 수 없습니다.", gr.update(visible=False)

        return "", gr.update(value=Image.open(path).convert("RGB"), visible=True)

    except Exception as e:
        print(f"에러 메시지: {e}")
        raise gr.Error("실행 중 오류가 발생했습니다.")


# ===========================================================
#  화면 구성
# ===========================================================

with gr.Blocks(title="이미지 파일 분류") as demo:
    gr.Markdown("# 🐧 이미지 파일 분류")

    result_state = gr.State(None)       # (분류, 확률)
    selected_file = gr.State(None)      # 표에서 선택한 사진 파일명

    # ---------- 2. 이미지 선택 -> 분류 -> DB 저장 ----------
    image_in = gr.Image(
        type="pil",
        label="분류할 이미지 파일을 선택하세요.",
        sources=["upload"],
        height=400,
    )
    result_md = gr.Markdown("ℹ️ 이미지 파일을 선택하세요.")
    save_btn = gr.Button("DB 저장하기", visible=False)
    save_msg = gr.Markdown()

    # ---------- 3. 이미지 검색 ----------
    gr.Markdown("## 이미지 검색")
    choice = gr.Radio(list(choices), value="전체", label="분류")
    table = gr.Dataframe(headers=COLUMNS, interactive=False, wrap=True)
    view_btn = gr.Button("사진 보기")
    photo_msg = gr.Markdown()
    photo = gr.Image(label="선택한 사진", interactive=False, visible=False, width=300)

    # ---------- 이벤트 연결 ----------
    image_in.change(
        classify_image,
        inputs=image_in,
        outputs=[result_md, result_state, save_btn, save_msg],
    )
    save_btn.click(
        save_result,
        inputs=[image_in, result_state, choice],
        outputs=[save_msg, table, selected_file, photo, photo_msg],
    )
    choice.change(
        search_images,
        inputs=choice,
        outputs=[table, selected_file, photo, photo_msg],
    )
    table.select(select_row, inputs=None, outputs=selected_file)
    view_btn.click(show_photo, inputs=selected_file, outputs=[photo_msg, photo])

    # 페이지를 열 때 저장된 기록을 보여줌
    demo.load(load_table, inputs=choice, outputs=table)


if __name__ == "__main__":
    demo.launch()
