
from unittest.mock import patch

from django.test import TestCase
from django.test.utils import override_settings
from django.urls import reverse

from .demo import DEMO_TEXT
from .models import Flashcard, Source


class SourceDetailTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(
            title="Компьютерные сети",
            text=DEMO_TEXT,
            generation_mode="demo",
        )

        self.card = Flashcard.objects.create(
            source=self.source,
            position=1,
            question="Что такое IP-адрес?",
            answer="IP-адрес — это адрес устройства в сети.",
            source_quote=(
                "IP-адрес — это адрес устройства в IP-сети; "
                "он нужен для доставки пакетов получателю."
            ),
        )

    def test_source_detail_page_opens(self):
        response = self.client.get(
            reverse("source_detail", args=[self.source.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.source.title)
        self.assertContains(response, self.card.question)

    def test_answer_and_quote_are_available_on_detail_page(self):
        response = self.client.get(
            reverse("source_detail", args=[self.source.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.card.answer)
        self.assertContains(response, self.card.source_quote)
        self.assertContains(response, "Показать ответ и цитату")

    def test_refresh_does_not_create_extra_records(self):
        sources_before = Source.objects.count()
        cards_before = Flashcard.objects.count()

        url = reverse("source_detail", args=[self.source.pk])

        self.client.get(url)
        self.client.get(url)

        self.assertEqual(Source.objects.count(), sources_before)
        self.assertEqual(Flashcard.objects.count(), cards_before)

    def test_missing_source_returns_404(self):
        response = self.client.get(
            reverse("source_detail", args=[999999])
        )

        self.assertEqual(response.status_code, 404)


class HomeGenerationTests(TestCase):
    @override_settings(TEACHME_MODE="demo")
    def test_invalid_demo_text_is_not_saved(self):
        text = (
            "Это другой учебный текст для проверки ошибки DEMO. "
            "Он достаточно длинный, чтобы пройти проверку формы, "
            "но не совпадает с демонстрационным конспектом."
        )

        response = self.client.post(
            reverse("home"),
            {
                "title": "Проверка ошибки",
                "text": text,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].non_field_errors())

        self.assertEqual(Source.objects.count(), 0)
        self.assertEqual(Flashcard.objects.count(), 0)

    @patch("study.views.generate_cards")
    def test_successful_generation_saves_source_and_cards(
        self, mock_generate
    ):
        mock_generate.return_value = [
            {
                "question": "Вопрос 1",
                "answer": "Ответ 1",
                "source_quote": "Цитата 1",
            },
            {
                "question": "Вопрос 2",
                "answer": "Ответ 2",
                "source_quote": "Цитата 2",
            },
            {
                "question": "Вопрос 3",
                "answer": "Ответ 3",
                "source_quote": "Цитата 3",
            },
        ]

        text = "А" * 100

        response = self.client.post(
            reverse("home"),
            {
                "title": "Тестовый конспект",
                "text": text,
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Source.objects.count(), 1)
        self.assertEqual(Flashcard.objects.count(), 3)

        source = Source.objects.get(title="Тестовый конспект")

        self.assertRedirects(
            response,
            reverse("source_detail", args=[source.pk]),
        )
