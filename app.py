import json
import os
from pathlib import Path
from urllib.parse import quote

import requests
import streamlit as st
from dotenv import load_dotenv
from google import genai

from src.audio_service import speak
from src.prompt import Prompts


# =========================
# INITIAL SETUP
# =========================

load_dotenv()

APP_DIR = Path(__file__).parent
MEDIA_DIR = APP_DIR / "generated_media"
MEDIA_DIR.mkdir(exist_ok=True)


# =========================
# GEMINI CLIENT
# =========================

@st.cache_resource
def get_gemini_client():
    api_key = os.getenv("API_KEY")

    if not api_key:
        st.error("API_KEY not found in .env")
        st.stop()

    return genai.Client(api_key=api_key)


# =========================
# SESSION STATE
# =========================

def init_session_state():
    defaults = {
        "chat_history": [],
        "current_scene": None,
        "scene_number": 0,
        "last_genre": "",
        "last_art_style": "",
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def reset_story():
    st.session_state.chat_history = []
    st.session_state.current_scene = None
    st.session_state.scene_number = 0


# =========================
# JSON PARSER
# =========================

def clean_json_response(raw_text: str) -> str:
    raw_text = raw_text.strip()

    if raw_text.startswith("```"):
        raw_text = (
            raw_text.replace("```json", "")
            .replace("```", "")
            .strip()
        )

    start = raw_text.find("{")
    end = raw_text.rfind("}")

    if start == -1 or end == -1:
        raise ValueError("No JSON found in Gemini response.")

    return raw_text[start:end + 1]


def parse_scene(raw_text: str):

    scene = json.loads(clean_json_response(raw_text))

    required = [
        "story_text",
        "image_prompt",
        "options",
    ]

    for key in required:
        if key not in scene:
            raise ValueError(f"Missing key: {key}")

    if not isinstance(scene["options"], list):
        raise ValueError("Options must be a list.")

    if len(scene["options"]) < 2:
        raise ValueError("Need at least two choices.")

    scene["options"] = [
        str(choice).strip()
        for choice in scene["options"]
        if str(choice).strip()
    ]

    return scene


# =========================
# IMAGE GENERATION
# =========================

def fetch_pollinations_image(
    image_prompt: str,
    scene_number: int,
):

    try:

        encoded = quote(image_prompt)

        url = (
            f"https://image.pollinations.ai/prompt/"
            f"{encoded}"
            "?width=768"
            "&height=512"
            "&nologo=true"
        )

        response = requests.get(
            url,
            timeout=60,
        )

        response.raise_for_status()

        image_path = MEDIA_DIR / f"scene_{scene_number}.png"

        image_path.write_bytes(response.content)

        return str(image_path)

    except Exception:

        st.warning("Image generation failed.")

        return None


# =========================
# AUDIO
# =========================

def generate_audio(
    story_text: str,
    scene_number: int,
):

    try:

        return speak(
            story_text,
            str(
                MEDIA_DIR /
                f"scene_{scene_number}.mp3"
            ),
        )

    except Exception:

        return None
    
# =========================
# STORY CONTEXT
# =========================

def build_story_context():

    if not st.session_state.chat_history:
        return "This is the beginning of the story."

    history = []

    for item in st.session_state.chat_history[-5:]:

        history.append(
            f"""
Player Choice:
{item["choice"]}

Scene:
{item["story_text"]}
"""
        )

    return "\n".join(history)


# =========================
# GENERATE STORY
# =========================

def generate_scene(
    player_action: str,
    story_genre: str,
    art_style: str,
):

    client = get_gemini_client()

    prompt = Prompts.prompt(
        user_story=player_action,
        story_genre=story_genre,
        art_style=art_style,
        previous_story=build_story_context(),
    )

    with st.spinner("Generating next scene..."):

        try:

            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
            )

            if response is None:
                st.error("Gemini returned no response.")
                return

            if not getattr(response, "text", None):
                st.error("Gemini returned an empty response.")
                return

            st.subheader("Gemini Raw Response")
            st.code(response.text)

            scene = parse_scene(response.text)

        except Exception as e:

            st.exception(e)
            return

    # -------------------------
    # Scene Number
    # -------------------------

    st.session_state.scene_number += 1

    scene["image_path"] = fetch_pollinations_image(
        scene["image_prompt"],
        st.session_state.scene_number,
    )

    scene["audio_path"] = generate_audio(
        scene["story_text"],
        st.session_state.scene_number,
    )

    st.session_state.current_scene = scene

    st.session_state.chat_history.append(
        {
            "choice": player_action,
            "story_text": scene["story_text"],
            "options": scene["options"],
        }
    )


# =========================
# PAGE CONFIG
# =========================

st.set_page_config(
    page_title=" StoryVerse AI",
    page_icon="📖",
    layout="wide",
)

init_session_state()

st.title(" StoryVerse AI")
st.caption(
    "Create your own adventure with AI."
)


# =========================
# SIDEBAR
# =========================

with st.sidebar:

    st.header("⚙ Story Settings")

    story_genre = st.selectbox(
        "Genre",
        [
            "Fantasy",
            "Horror",
            "Romantic",
            "Mystery",
            "Sci-Fi",
            "Thriller",
        ],
    )

    art_style = st.selectbox(
        "Art Style",
        [
            "Anime",
            "Manga",
            "Watercolor",
            "Cinematic",
            "Kids Storybook",
        ],
    )

    if st.button(
        "🔄 Reset Story",
        use_container_width=True,
    ):
        reset_story()
        st.rerun()


# =========================
# RESET IF SETTINGS CHANGE
# =========================

if (
    story_genre != st.session_state.last_genre
    or
    art_style != st.session_state.last_art_style
):

    st.session_state.last_genre = story_genre
    st.session_state.last_art_style = art_style

    reset_story()

# =========================
# START SCREEN
# =========================

if st.session_state.current_scene is None:

    initial_story = st.text_area(
        "Start your story",
        height=180,
        placeholder="Example: A young explorer discovers an ancient glowing map hidden beneath an old temple...",
    )

    if st.button(
        "🚀 Generate Story",
        type="primary",
        use_container_width=True,
    ):

        if not initial_story.strip():

            st.warning("Please enter a story prompt.")

        else:

            generate_scene(
                initial_story,
                story_genre,
                art_style,
            )

            st.rerun()


# =========================
# SHOW CURRENT SCENE
# =========================

else:

    scene = st.session_state.current_scene

    col1, col2 = st.columns([1.2, 1])

    with col1:

        if scene.get("image_path"):

            st.image(
                scene["image_path"],
                use_container_width=True,
            )

        else:

            st.info("Image not available.")

    with col2:

        st.subheader(
            f"Scene {st.session_state.scene_number}"
        )

        st.write(scene["story_text"])

        if scene.get("audio_path"):

            st.audio(
                scene["audio_path"],
                format="audio/mp3",
            )

    st.divider()

    st.subheader("Choose your next action")

    for i, option in enumerate(scene["options"]):

        if st.button(
            option,
            key=f"choice_{st.session_state.scene_number}_{i}",
            use_container_width=True,
        ):

            generate_scene(
                option,
                story_genre,
                art_style,
            )

            st.rerun()


# =========================
# STORY HISTORY
# =========================

with st.expander("📜 Story History"):

    if not st.session_state.chat_history:

        st.write("No story generated yet.")

    else:

        for index, item in enumerate(
            st.session_state.chat_history,
            start=1,
        ):

            st.markdown(
                f"### Scene {index}"
            )

            st.markdown(
                f"**Choice:** {item['choice']}"
            )

            st.write(item["story_text"])

            st.divider()


# =========================
# FOOTER
# =========================

st.markdown("---")

st.caption(
    "Built with ❤️ using Streamlit • Gemini • Pollinations AI • gTTS"
)
