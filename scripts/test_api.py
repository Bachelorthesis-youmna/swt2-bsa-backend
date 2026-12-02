import os
import sys
from openai import APIError, OpenAI


def main():
    api_key = os.environ.get("ACADEMIC_CLOUD_API_KEY")
    if not api_key:
        sys.exit("Die Umgebungsvariable ACADEMIC_CLOUD_API_KEY ist nicht gesetzt.")

    try:
        with OpenAI(
            api_key=api_key,
            base_url="https://chat-ai.academiccloud.de/v1",
            timeout=30.0,
            max_retries=0,
        ) as client:
            response = client.chat.completions.create(
                model="deepseek-v4-flash-0731",
                messages=[
                    {
                        "role": "user",
                        "content": "Was ist Maven? Antworte in einem Satz.",
                    }
                ],
            )
    except APIError as error:
        status = getattr(error, "status_code", None)
        detail = f" (HTTP {status})" if status is not None else ""
        sys.exit(f"Der API-Aufruf ist fehlgeschlagen{detail}.")

    if not response.choices:
        sys.exit("Die API hat keine Modellantwort geliefert.")

    print("Modellantwort:")
    print(response.choices[0].message.content or "[Keine Textantwort erhalten]")

    usage = response.usage
    if usage is not None:
        input_tokens = getattr(usage, "prompt_tokens", None)
        output_tokens = getattr(usage, "completion_tokens", None)
        if input_tokens is not None:
            print(f"Input-Tokens: {input_tokens}")
        if output_tokens is not None:
            print(f"Output-Tokens: {output_tokens}")
        if input_tokens is None and output_tokens is None:
            print("Tokenverbrauch nicht verfügbar.")
    else:
        print("Tokenverbrauch nicht verfügbar.")


if __name__ == "__main__":
    main()
