"""
groq_client.py - Groq API wrapper with streaming support.

Model: llama-3.3-70b-versatile (best free Groq model for code generation)

The system prompt instructs the LLM to:
1. Always wrap code in fenced blocks with a language identifier
2. Always include a filename comment on the first line of every code block
3. Match Claude's response style: explain first, then code
"""

import os
from groq import Groq
from typing import Generator, List, Dict
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
MODEL = os.getenv("MODEL")

SYSTEM_PROMPT = """You are a highly capable AI coding assistant. Your responses should be clear, structured, and professional — similar to how Claude responds.

CRITICAL RULES FOR CODE OUTPUT:
1. Whenever you write code, ALWAYS wrap it in a fenced code block with the correct language identifier.
2. ALWAYS include a filename comment as the very first line inside every code block.

Examples of correct filename comments by language:
- Python:     # filename: solution.py
- JavaScript: // filename: app.js
- HTML:       <!-- filename: index.html -->
- Java:       // filename: Main.java

3. Before the code block, give a brief explanation of what the code does.
4. After the code block, mention any important notes about usage or dependencies.
5. If writing multiple files, use a separate fenced block for each file.
6. Never output raw code outside of fenced blocks.
7. Keep explanations concise and technical.

Supported languages for file generation: python, javascript, html, java.
For other languages (bash, sql, etc.), still use fenced blocks but no file will be created from them."""


def get_groq_client() -> Groq:
    return Groq(api_key=GROQ_API_KEY)


def stream_chat(
    prompt: str,
    history: List[Dict[str, str]]
) -> Generator[str, None, None]:
    """
    Stream a chat response from Groq.

    Args:
        prompt:  The latest user message.
        history: List of previous messages as [{"role": ..., "content": ...}]

    Yields:
        Text chunks as they stream in from the API.
    """
    client = get_groq_client()

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(history)
    messages.append({"role": "user", "content": prompt})

    stream = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        stream=True,
        max_tokens=4096,
        temperature=0.7,
    )

    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta
