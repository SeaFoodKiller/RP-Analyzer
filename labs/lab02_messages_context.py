import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

TURN_1 = """
Investigation scope:
Project: clearing
Environment: SIT2
Baseline launch ID: 81027
Candidate launch ID: 81043
Investigation reference: CCD-X7K92

Acknowledge the investigation scope.
"""

TURN_2 = """
What is the candidate launch ID?
"""

TURN_3 = """
What is the investigation reference?
"""


load_dotenv()

MODEL = os.environ["GEMINI_MODEL"]

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

SYSTEM_INSTRUCTION = """
You are a ReportPortal investigation assistant.

Answer only from the supplied conversation context.
Never invent missing investigation information.

If the requested information is unavailable,
respond with exactly: UNKNOWN

For factual questions, return only the requested value.
"""

CONFIG = types.GenerateContentConfig(
    system_instruction=SYSTEM_INSTRUCTION,
    temperature=0.0,
)


def inspect_response(label, response):
    usage = response.usage_metadata

    print(f"\n[{label}]")
    print(f"Response: {response.text}")

    if usage:
        print(f"Input tokens: {usage.prompt_token_count}")
        print(f"Output tokens: {usage.candidates_token_count}")
        print(f"Total tokens: {usage.total_token_count}")
        print(f"Thinking tokens: {usage.thoughts_token_count}")
        print(f"Tool prompt tokens: {usage.tool_use_prompt_token_count}")
        print(f"Cached tokens: {usage.cached_content_token_count}")


def experiment_a():
    for index, prompt in enumerate([TURN_1, TURN_2, TURN_3], start=1):
        response = client.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=CONFIG,
        )

        inspect_response(
            f"Experiment A - Turn {index}",
            response,
        )


def build_user_message(text: str) -> types.Content:
    return types.Content(
        role="user",
        parts=[types.Part.from_text(text=text)],
    )


def experiment_b():
    history: list[types.Content] = []

    for index, prompt in enumerate([TURN_1, TURN_2, TURN_3], start=1):
        # TODO 1:
        # Convert the prompt into a user message.
        message = build_user_message(text=prompt)
        # Append it to conversation history.
        history.append(message)

        # TODO 2:
        # Call generate_content().
        response = client.models.generate_content(
            model=MODEL,
            contents=history,
            config=CONFIG,
        )

        # What should be passed as contents?

        # TODO 3:
        # Extract the model's Content from the response.
        # Append it to conversation history.
        content = response.candidates[0].content
        history.append(content)

        # TODO 4:
        # Print the response and token usage.
        # Print the length and roles of history.
        inspect_response(
            f"Experiment A - Turn {index}",
            response,
        )
        print(f"Current hisotry length is {len(history)}")

    return history


def experiment_c():
    chat = client.chats.create(
        model=MODEL,
        config=CONFIG,
    )

    for index, prompt in enumerate([TURN_1, TURN_2, TURN_3], start=1):
        response = chat.send_message(prompt)

        inspect_response(
            f"Experiment C - Turn {index}",
            response,
        )

    for message in chat.get_history():
        print(message.role, message.parts)

    return chat


if __name__ == "__main__":
    # experiment_a()
    # experiment_b()
    # experiment_c()
    chat_1 = experiment_c()

    chat_2 = client.chats.create(
        model=MODEL,
        config=CONFIG,
    )

    response = chat_2.send_message(TURN_2)

    inspect_response("New session", response)
