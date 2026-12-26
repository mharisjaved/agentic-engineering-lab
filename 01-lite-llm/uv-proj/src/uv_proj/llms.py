import os

from litellm import completion

# Read the key from the environment; never commit it.
GEMINI_KEY = os.environ["GEMINI_API_KEY"]

def gemini2():
    response = completion(
        model="gemini/gemini-2.0-flash-exp",
        api_key=GEMINI_KEY,
        messages=[{ "content": "Hello, how are you?","role": "user"}]
    )

    print(response.choices[0].message.content)