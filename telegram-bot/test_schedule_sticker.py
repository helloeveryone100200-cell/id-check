import asyncio
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN_FOR_SCHEDULE_STICKER_TEST")

import main as bot


class _Collection:
    def __init__(self):
        self.rows = {}

    def replace_one(self, query, document, upsert=False):
        self.rows[query["_id"]] = dict(document)
        return SimpleNamespace(upserted_id=query["_id"])

    def find(self, query=None):
        return [dict(row) for row in self.rows.values()]


class _DB:
    def __init__(self):
        self.schedules = _Collection()

    def __getitem__(self, name):
        if name != "schedules":
            raise KeyError(name)
        return self.schedules


class ScheduleStickerTests(unittest.TestCase):
    def test_schedule_set_message_captures_sticker_file_id(self):
        async def scenario():
            sticker = SimpleNamespace(file_id="telegram-sticker-file-id")
            message = SimpleNamespace(sticker=sticker, text=None)
            user_data = {"new_schedule_hour": 9, "new_schedule_minute": 30}
            context = SimpleNamespace(
                user_data=user_data,
                application=SimpleNamespace(bot_data={}),
            )
            update = SimpleNamespace(effective_message=message)

            with patch.object(bot, "_reply_custom", new=AsyncMock()):
                state = await bot.schedule_set_message(update, context)

            self.assertEqual(state, bot.SCHEDULE_SELECT_TYPE)
            self.assertEqual(user_data["new_schedule_message"], "[Sticker]")
            self.assertEqual(user_data["new_schedule_media_type"], "sticker")
            self.assertEqual(
                user_data["new_schedule_file_id"],
                "telegram-sticker-file-id",
            )

        asyncio.run(scenario())

    def test_scheduler_sends_sticker_instead_of_text(self):
        async def scenario():
            sticker_bot = SimpleNamespace(send_sticker=AsyncMock(), send_message=AsyncMock())
            context = SimpleNamespace(
                job=SimpleNamespace(data={"sched_id": "sticker01"}),
                application=SimpleNamespace(
                    bot_data={
                        "schedules": {
                            "sticker01": {
                                "message": "[Sticker]",
                                "media_type": "sticker",
                                "file_id": "saved-sticker-file-id",
                                "group_ids": [-1001234567890],
                                "type": "daily",
                            }
                        }
                    },
                    bot=sticker_bot,
                    persistence=None,
                ),
            )

            await bot.scheduled_message_job(context)

            sticker_bot.send_sticker.assert_awaited_once_with(
                chat_id=-1001234567890,
                sticker="saved-sticker-file-id",
            )
            sticker_bot.send_message.assert_not_awaited()

        asyncio.run(scenario())

    def test_text_schedule_delivery_remains_backward_compatible(self):
        async def scenario():
            sender = SimpleNamespace(send_sticker=AsyncMock(), send_message=AsyncMock())
            context = SimpleNamespace(
                job=SimpleNamespace(data={"sched_id": "text001"}),
                application=SimpleNamespace(
                    bot_data={
                        "schedules": {
                            "text001": {
                                "message": "Existing scheduled message",
                                "group_ids": [-1001234567890],
                                "type": "daily",
                            }
                        }
                    },
                    bot=sender,
                    persistence=None,
                ),
            )

            await bot.scheduled_message_job(context)

            sender.send_message.assert_awaited_once_with(
                chat_id=-1001234567890,
                text="Existing scheduled message",
            )
            sender.send_sticker.assert_not_awaited()

        asyncio.run(scenario())

    def test_mongo_save_and_restore_preserves_sticker_metadata(self):
        db = _DB()
        schedule = {
            "hour": 8,
            "minute": 15,
            "message": "[Sticker]",
            "group_ids": [-1001234567890],
            "type": "daily",
            "media_type": "sticker",
            "file_id": "persistent-sticker-file-id",
        }

        with patch.object(bot, "get_mongo_db", return_value=db):
            self.assertTrue(bot.save_schedule_to_mongo("sticker02", schedule))

            restored = {}
            bot.load_persistent_schedules(restored)

        self.assertEqual(
            restored["schedules"]["sticker02"]["media_type"],
            "sticker",
        )
        self.assertEqual(
            restored["schedules"]["sticker02"]["file_id"],
            "persistent-sticker-file-id",
        )
        self.assertEqual(
            restored["schedules"]["sticker02"]["message"],
            "[Sticker]",
        )


if __name__ == "__main__":
    unittest.main()
