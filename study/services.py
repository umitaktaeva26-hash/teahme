
import json
import socket
from copy import deepcopy
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings

from .demo import DEMO_TEXT, DEMO_CARDS


class GenerationError(Exception):
    """Безопасная ошибка генерации карточек."""


def validate_cards(payload, text):
    if not isinstance(payload, dict) or set(payload.keys()) != {"cards"}:
        raise GenerationError("Ответ должен содержать объект с полем cards.")

    cards = payload["cards"]

    if not isinstance(cards, list) or not 3 <= len(cards) <= 8:
        raise GenerationError("Количество карточек должно быть от 3 до 8.")

    validated = []
    seen_questions = set()

    for card in cards:
        if not isinstance(card, dict):
            raise GenerationError("Одна из карточек имеет неправильный формат.")

        if set(card.keys()) != {"question", "answer", "source_quote"}:
            raise GenerationError("В карточке должны быть только question, answer и source_quote.")

        question = card["question"]
        answer = card["answer"]
        source_quote = card["source_quote"]

        if not all(isinstance(value, str) for value in (question, answer, source_quote)):
            raise GenerationError("Все поля карточки должны быть текстовыми.")

        question = question.strip()
        answer = answer.strip()

        if not question or len(question) > 300:
            raise GenerationError("Вопрос пустой или превышает 300 символов.")

        if not answer or len(answer) > 1600:
            raise GenerationError("Ответ пустой или превышает 1600 символов.")

        if not source_quote.strip() or len(source_quote) > 1600:
            raise GenerationError("Цитата пустая или превышает 1600 символов.")

        question_key = question.casefold()
        if question_key in seen_questions:
            raise GenerationError("В карточках обнаружены повторяющиеся вопросы.")

        if source_quote not in text:
            raise GenerationError(
                "Цитата одной из карточек не найдена в исходном конспекте."
            )

        seen_questions.add(question_key)

        validated.append({
            "question": question,
            "answer": answer,
            "source_quote": source_quote,
        })

    return validated


def _generate_live_cards(text):
    api_key = settings.GEMINI_API_KEY.strip()
    model = settings.GEMINI_MODEL.strip()

    if not api_key:
        raise GenerationError("Для режима LIVE не настроен GEMINI_API_KEY.")

    if not model:
        raise GenerationError("Для режима LIVE не настроен GEMINI_MODEL.")

    try:
        timeout = float(settings.GEMINI_TIMEOUT_SECONDS)
    except (TypeError, ValueError):
        raise GenerationError("Неправильно настроено время ожидания Gemini.")

    if not 1 <= timeout <= 60:
        raise GenerationError("Время ожидания Gemini должно быть от 1 до 60 секунд.")

    schema = {
        "type": "OBJECT",
        "properties": {
            "cards": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "question": {"type": "STRING"},
                        "answer": {"type": "STRING"},
                        "source_quote": {"type": "STRING"},
                    },
                    "required": ["question", "answer", "source_quote"],
                    "additionalProperties": False,
                },
                "minItems": 3,
                "maxItems": 8,
            }
        },
        "required": ["cards"],
        "additionalProperties": False,
    }

    prompt = (
        "Создай от 3 до 8 учебных карточек строго по данному конспекту.\n"
        "Верни JSON-объект с полем cards. Каждая карточка должна содержать "
        "только question, answer и source_quote.\n"
        "question — короткий вопрос, answer — понятный ответ, "
        "source_quote — дословное полное предложение из конспекта.\n"
        "Не придумывай цитаты. Не используй информацию вне конспекта.\n\n"
        "КОНСПЕКТ:\n"
        f"{text}"
    )

    request_data = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": schema,
        },
    }

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{quote(model, safe='-_.')}:generateContent"
    )

    request = Request(
        url,
        data=json.dumps(request_data, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=timeout) as response:
            response_data = json.loads(response.read().decode("utf-8"))

    except HTTPError as exc:
        if exc.code == 429:
            raise GenerationError("Gemini временно ограничил количество запросов. Попробуйте позже.")
        if exc.code == 503:
            raise GenerationError("Gemini сейчас перегружен. Попробуйте позже.")
        raise GenerationError("Gemini отклонил запрос. Проверьте настройки LIVE и модель.")

    except (URLError, TimeoutError, socket.timeout):
        raise GenerationError("Не удалось подключиться к Gemini или истекло время ожидания.")

    except (UnicodeDecodeError, json.JSONDecodeError):
        raise GenerationError("Gemini вернул ответ в неправильном формате.")

    try:
        candidates = response_data["candidates"]
        parts = candidates[0]["content"]["parts"]
        raw_text = "".join(
            part["text"] for part in parts if isinstance(part.get("text"), str)
        )

        if not raw_text:
            raise ValueError("Empty response")

        payload = json.loads(raw_text)

    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError):
        raise GenerationError("Не удалось прочитать JSON-ответ Gemini.")

    return validate_cards(payload, text)


def generate_cards(text):
    mode = settings.TEACHME_MODE

    if mode == "demo":
        if text != DEMO_TEXT:
            raise GenerationError(
                "В режиме DEMO доступны готовые карточки только для демонстрационного конспекта. "
                "Верните исходный текст примера или настройте режим LIVE."
            )

        return validate_cards(deepcopy(DEMO_CARDS), text)

    if mode == "live":
        return _generate_live_cards(text)

    raise GenerationError("Неизвестный режим. Используйте DEMO или LIVE.")
