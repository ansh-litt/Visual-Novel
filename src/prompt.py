class Prompts:
    @staticmethod
    def prompt(user_story: str, story_genre: str, art_style: str, previous_story: str = ""):
        story_context = previous_story or "This is the opening scene."

        prompt = f"""
You are the director and writer of an interactive choose-your-own-adventure visual novel.

Continue the story based on the player's latest action.

Latest player action:
"{user_story}"

Story so far:
"{story_context}"

Genre:
"{story_genre}"

Art Style:
"{art_style}"

Generate ONLY a valid JSON object.

Format:

{{
    "story_text": "<80-130 word story>",
    "image_prompt": "<Highly detailed cinematic prompt for Pollinations AI in {art_style} style>",
    "options": [
        "<choice 1>",
        "<choice 2>",
        "<choice 3>"
    ]
}}

Rules:

- Return ONLY JSON.
- No markdown.
- No explanation.
- No code block.
- Use double quotes.
- Return only 2 or 3 options.
"""

        return prompt