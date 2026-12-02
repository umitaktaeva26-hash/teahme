
from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse

from .demo import DEMO_TEXT
from .models import Flashcard, Source


class FlashcardEditorTests(TestCase):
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
            answer="IP-адрес — это адрес устройства.",
            source_quote=(
                "IP-адрес — это адрес устройства в IP-сети; "
                "он нужен для доставки пакетов получателю."
            ),
            is_verified=True,
        )

        self.sibling = Flashcard.objects.create(
            source=self.source,
            position=2,
            question="Для чего нужен DNS?",
            answer="DNS связывает имя сайта с IP-адресом.",
            source_quote=(
                "DNS сопоставляет доменное имя с IP-адресом, "
                "чтобы пользователь мог обращаться к сайту по имени."
            ),
            is_verified=False,
        )

        self.other_source = Source.objects.create(
            title="Другой конспект",
            text=DEMO_TEXT,
            generation_mode="demo",
        )

        self.other_card = Flashcard.objects.create(
            source=self.other_source,
            position=1,
            question="Вопрос другого конспекта",
            answer="Ответ другого конспекта",
            source_quote="Компьютерная сеть — это соединённые устройства,",
            is_verified=True,
        )

        self.edit_url = reverse("card_edit", args=[self.card.pk])
        self.delete_url = reverse("card_delete", args=[self.card.pk])
        self.review_url = reverse("card_review", args=[self.card.pk])
        self.detail_url = reverse(
            "source_detail", args=[self.source.pk]
        )

        patcher = patch("study.views.generate_cards")
        self.mock_generate = patcher.start()
        self.addCleanup(patcher.stop)

    def valid_edit_data(self):
        return {
            "question": "Обновлённый вопрос?",
            "answer": "Обновлённый ответ.",
            "source_quote": (
                "IP-адрес — это адрес устройства в IP-сети; "
                "он нужен для доставки пакетов получателю."
            ),
        }

    def test_edit_get_does_not_change_database(self):
        old_values = (
            self.card.question,
            self.card.answer,
            self.card.source_quote,
            self.card.is_verified,
        )

        response = self.client.get(self.edit_url)

        self.assertEqual(response.status_code, 200)

        self.card.refresh_from_db()
        new_values = (
            self.card.question,
            self.card.answer,
            self.card.source_quote,
            self.card.is_verified,
        )

        self.assertEqual(new_values, old_values)

    def test_valid_edit_changes_only_target_card_and_resets_status(self):
        data = self.valid_edit_data()
        data.update({
            "source": self.other_source.pk,
            "source_id": self.other_source.pk,
            "position": 99,
            "is_verified": "on",
        })

        response = self.client.post(self.edit_url, data)

        self.assertRedirects(response, self.detail_url)

        self.card.refresh_from_db()
        self.sibling.refresh_from_db()
        self.other_card.refresh_from_db()

        self.assertEqual(self.card.question, "Обновлённый вопрос?")
        self.assertEqual(self.card.answer, "Обновлённый ответ.")
        self.assertEqual(self.card.source_id, self.source.pk)
        self.assertEqual(self.card.position, 1)
        self.assertFalse(self.card.is_verified)

        self.assertEqual(self.sibling.question, "Для чего нужен DNS?")
        self.assertFalse(self.sibling.is_verified)

        self.assertEqual(
            self.other_card.question,
            "Вопрос другого конспекта",
        )

    def test_invalid_edit_does_not_save_changes(self):
        original = (
            self.card.question,
            self.card.answer,
            self.card.source_quote,
            self.card.is_verified,
        )

        invalid_data = [
            {
                "question": "",
                "answer": "Новый ответ",
                "source_quote": self.card.source_quote,
            },
            {
                "question": "Q" * 301,
                "answer": "Новый ответ",
                "source_quote": self.card.source_quote,
            },
            {
                "question": "Новый вопрос",
                "answer": "",
                "source_quote": self.card.source_quote,
            },
            {
                "question": "Новый вопрос",
                "answer": "Новый ответ",
                "source_quote": "Такой цитаты нет в конспекте.",
            },
        ]

        for data in invalid_data:
            with self.subTest(data=data):
                response = self.client.post(self.edit_url, data)

                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].errors)

                self.card.refresh_from_db()
                current = (
                    self.card.question,
                    self.card.answer,
                    self.card.source_quote,
                    self.card.is_verified,
                )
                self.assertEqual(current, original)

    def test_delete_get_does_not_delete_card(self):
        response = self.client.get(self.delete_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Отмена")

        self.assertTrue(
            Flashcard.objects.filter(pk=self.card.pk).exists()
        )
        self.assertTrue(
            Source.objects.filter(pk=self.source.pk).exists()
        )

    def test_delete_post_deletes_only_selected_card(self):
        response = self.client.post(self.delete_url)

        self.assertRedirects(response, self.detail_url)

        self.assertFalse(
            Flashcard.objects.filter(pk=self.card.pk).exists()
        )
        self.assertTrue(
            Flashcard.objects.filter(pk=self.sibling.pk).exists()
        )
        self.assertTrue(
            Source.objects.filter(pk=self.source.pk).exists()
        )

    def test_review_get_is_not_allowed(self):
        response = self.client.get(self.review_url)

        self.assertEqual(response.status_code, 405)

        self.card.refresh_from_db()
        self.assertTrue(self.card.is_verified)

    def test_review_verify_and_repeated_verify(self):
        self.card.is_verified = False
        self.card.save(update_fields=["is_verified"])

        response = self.client.post(
            self.review_url,
            {"action": "verify"},
        )

        self.assertRedirects(response, self.detail_url)
        self.card.refresh_from_db()
        self.assertTrue(self.card.is_verified)

        response = self.client.post(
            self.review_url,
            {"action": "verify"},
        )

        self.assertRedirects(response, self.detail_url)
        self.card.refresh_from_db()
        self.assertTrue(self.card.is_verified)

    def test_review_reset(self):
        response = self.client.post(
            self.review_url,
            {"action": "reset"},
        )

        self.assertRedirects(response, self.detail_url)

        self.card.refresh_from_db()
        self.assertFalse(self.card.is_verified)

    def test_invalid_review_action_does_not_save(self):
        response = self.client.post(
            self.review_url,
            {"action": "unknown"},
        )

        self.assertEqual(response.status_code, 400)

        self.card.refresh_from_db()
        self.assertTrue(self.card.is_verified)

    def test_filters_and_counters_are_limited_to_current_source(self):
        response = self.client.get(
            self.detail_url,
            {"filter": "pending"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_count"], 2)
        self.assertEqual(response.context["verified_count"], 1)
        self.assertEqual(response.context["pending_count"], 1)

        visible_cards = list(response.context["cards"])
        self.assertEqual([card.pk for card in visible_cards], [
            self.sibling.pk
        ])

        response = self.client.get(
            self.detail_url,
            {"filter": "verified"},
        )

        self.assertEqual(response.status_code, 200)
        visible_cards = list(response.context["cards"])
        self.assertEqual([card.pk for card in visible_cards], [
            self.card.pk
        ])

    def test_empty_filter_shows_message_and_all_cards_link(self):
        self.card.is_verified = True
        self.card.save(update_fields=["is_verified"])

        self.sibling.is_verified = True
        self.sibling.save(update_fields=["is_verified"])

        response = self.client.get(
            self.detail_url,
            {"filter": "pending"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_count"], 2)
        self.assertEqual(response.context["verified_count"], 2)
        self.assertEqual(response.context["pending_count"], 0)
        self.assertContains(
            response,
            "Нет карточек, ожидающих проверки",
        )
        self.assertContains(response, "?filter=all")

    def test_empty_source_displays_empty_state(self):
        empty_source = Source.objects.create(
            title="Пустой конспект",
            text=DEMO_TEXT,
            generation_mode="demo",
        )

        response = self.client.get(
            reverse("source_detail", args=[empty_source.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_count"], 0)
        self.assertEqual(response.context["verified_count"], 0)
        self.assertEqual(response.context["pending_count"], 0)
        self.assertContains(response, "Карточек пока нет")

    def test_unknown_card_ids_return_404(self):
        missing_id = 999999

        urls = [
            reverse("card_edit", args=[missing_id]),
            reverse("card_delete", args=[missing_id]),
            reverse("card_review", args=[missing_id]),
        ]

        for url in urls:
            with self.subTest(url=url):
                response = self.client.post(
                    url,
                    {"action": "verify"},
                )
                self.assertEqual(response.status_code, 404)

    def test_unknown_source_id_returns_404(self):
        response = self.client.get(
            reverse("source_detail", args=[999999])
        )

        self.assertEqual(response.status_code, 404)

    def test_editor_actions_do_not_call_card_generation(self):
        self.client.get(self.edit_url)
        self.client.get(self.delete_url)
        self.client.get(self.detail_url, {"filter": "all"})
        self.client.post(self.review_url, {"action": "verify"})

        self.mock_generate.assert_not_called()


class FlashcardEditorCsrfTests(TestCase):
    def setUp(self):
        self.source = Source.objects.create(
            title="Конспект",
            text=DEMO_TEXT,
            generation_mode="demo",
        )

        self.card = Flashcard.objects.create(
            source=self.source,
            position=1,
            question="Вопрос?",
            answer="Ответ.",
            source_quote=(
                "IP-адрес — это адрес устройства в IP-сети; "
                "он нужен для доставки пакетов получателю."
            ),
        )

        self.client = Client(enforce_csrf_checks=True)

    def test_edit_post_requires_csrf_token(self):
        url = reverse("card_edit", args=[self.card.pk])

        response = self.client.post(
            url,
            {
                "question": "Новый вопрос?",
                "answer": "Новый ответ.",
                "source_quote": self.card.source_quote,
            },
        )

        self.assertEqual(response.status_code, 403)

    def test_review_post_requires_csrf_token(self):
        url = reverse("card_review", args=[self.card.pk])

        response = self.client.post(
            url,
            {"action": "verify"},
        )

        self.assertEqual(response.status_code, 403)

        self.card.refresh_from_db()
        self.assertFalse(self.card.is_verified)

    def test_delete_post_requires_csrf_token(self):
        url = reverse("card_delete", args=[self.card.pk])

        response = self.client.post(url)

        self.assertEqual(response.status_code, 403)
        self.assertTrue(
            Flashcard.objects.filter(pk=self.card.pk).exists()
        )
