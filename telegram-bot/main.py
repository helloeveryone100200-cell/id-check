import os
import re
import io
import math
import logging
import asyncio
import signal
import time as time_module
import secrets
from collections.abc import Mapping
from html import escape as html_escape
import threading
import pytz
import requests
import json
from datetime import datetime, time, timedelta
from pymongo import MongoClient
from pymongo.errors import PyMongoError

try:
    from langdetect import detect as langdetect_detect
except Exception:
    langdetect_detect = None
from telegram.ext import (
    AIORateLimiter, Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler,
    PicklePersistence, filters
)
from telegram import (
    Update, Message, InlineKeyboardButton, InlineKeyboardMarkup,
    KeyboardButton, ReplyKeyboardMarkup,
    InputFile, BotCommand, BotCommandScopeChat, BotCommandScopeAllGroupChats, MessageEntity,
    ReactionTypeEmoji, ReactionTypeCustomEmoji
)
from telegram.ext import CallbackContext
from telegram.error import BadRequest
from web_server import keep_alive
from monthly_total import (
    BUTTON_TEXT as MONTHLY_TOTAL_BUTTON_TEXT,
    backfill_active_records,
    save_record as save_monthly_total_record,
    remove_record as remove_monthly_total_record,
    clear_active_records as clear_monthly_active_records,
    get_all_summary as monthly_total_all_summary,
    clear_all_records as clear_all_monthly_total_records,
    clear_all_records_for_month as auto_clear_all_monthly_total_records,
    total_command as monthly_total_command_impl,
    clear_callback as monthly_total_clear_callback_impl,
)

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

TOKEN = os.getenv('BOT_TOKEN')

ADMIN_IDS = [1455235685, 7196380140, 1827336632, 7039073770, 8746232946]

FEEDBACK_AWAITING = 3
BROADCAST_SELECT_CHAT = 10
BROADCAST_AWAITING_MESSAGE = 11
BROADCAST_CONFIRMATION = 12

SCHEDULE_SET_TIME = 20
SCHEDULE_SET_MESSAGE = 21
SCHEDULE_SELECT_TYPE = 23

BOT_SETTINGS_SELECT   = 40
BOT_SETTINGS_AWAITING = 41
BOT_SETTINGS_PHOTO    = 42

SETMSG_SELECT = 60
SETMSG_AWAIT  = 61
SETMSG_MENU_PAGE_SIZE = 8
STARTBTN_AWAIT = 70
PLUS_REACTION_AWAIT = 80

NUMBER_WORDS_BUTTON = "Numbers to Words Converter"


# ============================================================
# CUSTOM MESSAGES  (Owner-only /setmsg)
# ============================================================

CUSTOM_MSG_LABELS = {
    "welcome":          "🏠 Welcome / Start Message",
    "help":             "❓ Help Message",
    "cancelled":        "❌ /cancel — Cancelled message",
    "feedback_prompt":  "✉️ /feedback — Prompt message",
    "feedback_sent":    "✅ /feedback — Sent confirmation",
    "form":             "📋 /form — Full report template",
    "cleardata_ok":     "✅ /cleardata — Data deleted message",
    "cleardata_empty":  "📭 /cleardata — No data message",
    "cleardata_confirm":"⚠️ /cleardata — Confirmation prompt ({today} သုံးနိုင်)",
    "cleardata_cancelled":"❌ /cleardata — Cancelled confirmation message",
    "showdata_empty":   "📭 /showdata — No data message",
    "showdata_footer":  "💬 /showdata — Footer hint",
    "deposit_report_empty": "📭 Deposit Report — No Phone Number / ID records for today",
    "deposit_report_group_only": "🔒 Deposit Report — Group-only message",
    "total_plus_empty": "📊 /total_plus — No data message",
    "total_plus_footer":"💬 /total_plus — Footer hint",
    "reset_plus_empty": "📊 /reset_plus — No counter message",
    "reset_plus_ok":    "✅ /reset_plus — Reset success message",
    "reset_plus_confirm":"⚠️ /reset_plus — Confirmation prompt ({count} သုံးနိုင်)",
    "reset_plus_cancelled":"❌ /reset_plus — Cancelled confirmation message",
    "confirm_button":   "✅ Confirmation — Confirm button text",
    "cancel_button":    "❌ Confirmation — Cancel button text",
    "owner_only_action_denied": "🔒 Owner-only actions — Access denied message",
    # Customizable reply-keyboard buttons
    "showdata_button": "📊 Showdata — Reply Keyboard button",
    "deposit_report_button": "📄 Deposit Report — Group reply-keyboard button",
    "monthly_total_button": "📊 Monthly Total — Group reply-keyboard button",
    "monthly_total_message": "📊 Monthly Total — Main report (Article; {totals}, {empty}, {warning})",
    "monthly_total_row": "🧾 Monthly Total — Khaifa row format ({khaifa}, {count})",
    "monthly_total_empty": "📭 Monthly Total — Empty-data text",
    "monthly_total_warning": "⚠️ Monthly Total — Reminder / warning text",
    "monthly_total_group_only": "🔒 Monthly Total — Group-only message",
    "monthly_total_db_error": "❌ Monthly Total — Database read error",
    "monthly_total_clear_button": "🗑️ Monthly Total — Clear inline button",
    "monthly_total_admin_only": "🔒 Monthly Total — Group Admin permission alert",
    "monthly_total_no_data": "📭 Monthly Total — No data alert",
    "monthly_total_expired": "⌛ Monthly Total — Expired confirmation alert",
    "monthly_total_confirm_prompt": "⚠️ Monthly Total — Clear confirmation prompt (Article; {group_name}, {count})",
    "monthly_total_confirm_button": "✅ Monthly Total — Confirm inline button",
    "monthly_total_cancel_button": "❌ Monthly Total — Cancel inline button",
    "monthly_total_cancelled": "↩️ Monthly Total — Cancelled message",
    "monthly_total_clear_failed": "❌ Monthly Total — Clear failure message",
    "monthly_total_cleared": "✅ Monthly Total — Clear success message ({count})",
    "monthly_total_auto_clear": "🗓️ Monthly Total — Monthly auto-clear success (Article; {month}, {groups}, {submissions}, {cleared_at})",
    "monthly_total_auto_clear_failed": "⚠️ Monthly Total — Monthly auto-clear failure notice ({month})",
    "monthly_all_clear_button": "🧹 Monthly All Clear Data — Admin PM Reply Keyboard button",
    "total_plus_button": "🔢 Total Plus — Reply Keyboard button",
    "clear_data_button": "🗑️ Clear Data — Reply Keyboard button",
    "reset_plus_button": "🔄 Reset Plus — Reply Keyboard button",
    "clear_all_button": "🧹 Clear All — Reply Keyboard button",
    "reset_plus_all_button": "🔒 Reset Plus All — Reply Keyboard button",
    "number_words_button": "🔢 Number to Words Converter — Reply Keyboard button",
    # Group-specific schedule system
    "schedule_menu_button": "📅 Schedule — Group reply-keyboard button",
    "schedule_management_message": "📅 Schedule Management — Group menu message",
    "schedule_open_pm_prompt": "Open the requested schedule action in Bot PM",
    "schedule_pm_link_invalid": "Invalid or expired schedule PM link",
    "schedule_set_button": "⏰ Set Schedule — Inline keyboard button",
    "schedule_remove_button": "🗑️ Remove Schedule — Inline keyboard button",
    "schedule_button_invalid": "❌ Schedule button label must be one line with 1–64 characters",
    "schedule_button_duplicate": "❌ Reply Keyboard နှင့် Schedule button အမည်များ မတူညီရပါ။",
    "schedule_group_only": "🔒 Schedule unavailable in private chat",
    "schedule_admin_only": "🔒 Schedule permission denied — Group Owner/Admin only",
    "schedule_time_prompt": "⏰ Schedule time prompt (HH:MM)",
    "schedule_invalid_time": "❌ Invalid schedule time format",
    "schedule_invalid_time_value": "❌ Invalid schedule time value",
    "schedule_message_prompt": "💬 Schedule message prompt ({time})",
    "schedule_type_prompt": "📌 Schedule type prompt ({time})",
    "schedule_once_button": "1️⃣ One-time schedule type button",
    "schedule_daily_button": "🔁 Daily schedule type button",
    "schedule_cancel_button": "❌ Schedule setup cancel button",
    "schedule_cancelled": "❌ Schedule setup cancelled message",
    "schedule_missing_data": "❌ Schedule setup incomplete message",
    "schedule_save_failed": "❌ Schedule database save failure message",
    "schedule_create_failed": "❌ Schedule creation failure message",
    "schedule_saved": "✅ Schedule created confirmation ({fire_label}, {message}, {group_name}, {schedule_id})",
    "schedule_once_fire_label": "One-time firing date/time display ({datetime})",
    "schedule_daily_fire_label": "Daily firing time display ({time})",
    "schedule_type_once_label": "One-time schedule type name",
    "schedule_type_daily_label": "Daily schedule type name",
    "schedule_remove_prompt": "🗑️ Select schedule to remove prompt",
    "schedule_remove_none": "📭 No schedules in this group message",
    "schedule_remove_cancel_button": "↩️ Cancel schedule selection button",
    "schedule_remove_cancelled": "❌ Schedule removal cancelled message",
    "schedule_list_item": "Schedule picker button template ({time}, {type}, {id})",
    "schedule_remove_confirm": "⚠️ Schedule deletion prompt ({time}, {type}, {message}, {id})",
    "schedule_delete_button": "🗑️ Delete schedule — danger button",
    "schedule_delete_cancel_button": "❌ Cancel schedule deletion button",
    "schedule_delete_success": "✅ Schedule removed confirmation ({id}, {time})",
    "schedule_delete_failed": "❌ Schedule database deletion failure message",
    "schedule_not_found": "❌ Schedule not found in this group",
    "schedule_menu_restored": "Schedule reply keyboard restored message",
    "schedule_lists_prompt": "⏰ Current group schedule list header",
    "schedule_list_text_item": "Schedule list row ({i}, {id}, {type}, {time}, {group_count}, {message})",
    "schedule_set_command_description": "Command menu description for setting a group schedule",
    "schedule_remove_command_description": "Command menu description for removing a group schedule",
    "schedule_list_command_description": "Command menu description for listing this group's schedules",
    "plus_reaction":    "⚙️ Plus counter reaction",
    "plus_fmt":         "➕ Plus count format  ({count} သုံးပါ)",
    "digit_emoji":      "🔢 Animated number emoji (0→9 အစဉ်လိုက်)",
    # Plus / minus reply messages
    "plus_already":     "⚠️ Already counted reply",
    "minus_not_data":   "⚠️ Not deposit/plus data warning",
    "minus_del_entry":  "🗑️ Deposit entry deleted msg  ({entry} သုံးနိုင်)",
    "minus_del_plus":   "🗑️ Plus count removed msg  ({given_count} animated)",
    # Total plus display
    "total_plus_header":"📊 Plus counter header",
    "total_plus_row":   "📝 Counter row  ({i} {name} {count} animated)",
    "total_plus_grand": "🔢 Counter total line  ({grand_total} animated)",
    # 打枪 / သာချန်း reply
    "daqiang_reply":    "🎯 打枪/သာချန်း reply ({username_value} နှင့် {sender_mention} သုံးနိုင်)",
    # Green alert
    "green_alert":      "🟢 Green alert ({count} သုံးနိုင်)",
    # Scheduled admin notification
    "auto_clear":       "🧹 Auto Clear — daily admin notification",
    # Numbers to words converter
    "number_words_prompt": "🔢 Number converter link message",
    "number_words_link":   "🔗 Number converter link / username",
}

DEFAULT_MSGS: dict = {
    "welcome": (
        "မင်္ဂလာပါ။ {name}\n"
        "Bot အသုံးပြုနည်းသိအောင် /guide 📝 ကိုနှိပ်၍ကြည့်နိုင်ပါသည်။📌\n\n"
        "🧮 Bot PM တွင် math expression ရိုက်ပါ (e.g. 2+2)"
    ),
    "help": (
        "Bot commands:\n\n"
        " /form - Report template\n"
        " /showdata - Show today's data\n"
        " /cleardata - Clear today's data\n"
        " /total_plus - Plus counter\n"
        " /reset_plus - Reset plus counter\n"
        " /feedback - Send feedback to admin\n"
        " /guide - Usage guide\n"
        "🧮 Math: Bot PM တွင် expression ရိုက်ပါ (e.g. 2+2)"
    ),
    "cancelled":        "❌ Action cancelled.",
    "feedback_prompt": (
        "Admin ထံ စာပေးပို့နိုင်ပါသည်။\n\n"
        "(ရပ်လိုပါက /cancel)"
    ),
    "feedback_sent":    "သင်၏ မှတ်ချက်ကို Admin ထံ ပေးပို့ပြီးပါပြီ။",
    "form":              "📋 Deposit Report Form Template\n\nကော်ပီကူးယူ၍ ဖြည့်စွက်ပြီး ပို့ပေးပါ:\n\n",
    "cleardata_ok":      "✅ Data deleted for today ({today}).\n✅ Plus counter reset ပြုလုပ်ပြီးပါပြီ။",
    "cleardata_empty":   "No data found for today ({today}).",
    "cleardata_confirm": "⚠️ <b>ယနေ့ ({today}) data နှင့် Plus counter ကို ရှင်းလင်းမည်။</b>\n\nဆက်လုပ်မည်လား?",
    "cleardata_cancelled": "❌ Clear data လုပ်ဆောင်ချက်ကို cancel လုပ်လိုက်ပါပြီ။",
    "showdata_empty":    "No data collected yet for today ({today}) in this chat.",
    "showdata_footer":   "{mention} report ပြင်ဆင်ပြီးပါက /cleardata နှိပ်ပါ။",
    "deposit_report_empty": "ယနေ့ ({today}) အတွက် Phone Number နှင့် ID ပါဝင်သော Deposit Report မရှိသေးပါ။",
    "deposit_report_group_only": "Deposit Report ကို Group ထဲတွင်သာ အသုံးပြုနိုင်ပါသည်။",
    "total_plus_empty":  "📊 ဤ chat တွင် (+) reply မရှိသေးပါ။",
    "total_plus_footer": "{mention} အလုပ်ဆင်းမည်ဆိုပါက /reset_plus နှိပ်ခဲ့ပါ",
    "reset_plus_empty":  "📊 ဤ chat တွင် ရှင်လင်းစရာ Plus counter မရှိသေးပါ။",
    "reset_plus_ok":     "✅ Plus counter reset ပြုလုပ်ပြီးပါပြီ။\n🗑️ ဤ chat ရှိ အဖွဲ့ဝင် {count} ဦး၏ ကောင်တာများ ပြန်လည်သုညမှ စတင်ပြီ။",
    "reset_plus_confirm":"⚠️ ဤ chat ၏ Plus counter ({count} ဦး) ကို reset လုပ်မည်။\n\nဆက်လုပ်မည်လား?",
    "reset_plus_cancelled":"❌ Plus counter reset လုပ်ဆောင်ချက်ကို cancel လုပ်လိုက်ပါပြီ။",
    "confirm_button":   "✅ Confirm",
    "cancel_button":    "❌ Cancel",
    "owner_only_action_denied": "❌ ဤလုပ်ဆောင်ချက်ကို Bot Owner သာ အသုံးပြုနိုင်ပါသည်။",
    # Reply-keyboard labels (rendered as plain text if no custom emoji is configured)
    "showdata_button": "Showdata",
    "deposit_report_button": "Deposit Report",
    "monthly_total_button": MONTHLY_TOTAL_BUTTON_TEXT,
    "monthly_total_message": "📊 Monthly Total\n\n{totals}{empty}\n\n{warning}",
    "monthly_total_row": "{khaifa}   -   {count}",
    "monthly_total_empty": "ဤ Group တွင် Monthly Total အတွက် ရေတွက်ထားသော Khaifa data မရှိသေးပါ။",
    "monthly_total_warning": "ဤ Monthly Total Data ကို လကုန်ရန် နောက်ဆုံးရက်တွင် အလုပ်မဆင်းခင်အချိန်တွင် Monthly Clear Data ကို နှိပ်ပါ။ မနှိပ်ပါက Bot အသုံးပြုခွင့်ကို ပိတ်ပါမည်။",
    "monthly_total_group_only": "Monthly Total ကို Group Chat ထဲတွင်သာ အသုံးပြုနိုင်ပါသည်။",
    "monthly_total_db_error": "❌ Monthly Total Data ကို Database မှ ဖတ်၍မရပါ။",
    "monthly_total_clear_button": "Monthly Clear Data",
    "monthly_total_admin_only": "🔒 Group Owner/Admin သာ Monthly Clear Data ကို အသုံးပြုနိုင်ပါသည်။",
    "monthly_total_no_data": "Monthly Total data မရှိသေးပါ။",
    "monthly_total_expired": "⌛ Confirmation သက်တမ်းကုန်သွားပါပြီ။",
    "monthly_total_confirm_prompt": "⚠️ {group_name} ၏ Monthly Total Data ({count} records) အားလုံးကို Database မှ ရှင်းလင်းမည်။\n\nဆက်လုပ်မည်လား?",
    "monthly_total_confirm_button": "✅ Confirm",
    "monthly_total_cancel_button": "❌ Cancel",
    "monthly_total_cancelled": "↩️ Monthly Clear Data ကို ပယ်ဖျက်လိုက်ပါပြီ။ Data များ မပြောင်းလဲပါ။",
    "monthly_total_clear_failed": "❌ Database error — Monthly Data များကို မဖျက်နိုင်ပါ။",
    "monthly_total_cleared": "✅ Monthly Total Data ရှင်းလင်းပြီးပါပြီ။\n🗑️ Record {count} ခု ဖျက်ပြီးပါပြီ။",
    "monthly_total_auto_clear": (
        "✅ Monthly Total Auto Clear ပြီးပါပြီ။\n\n"
        "📅 ရှင်းလင်းထားသော လ: {month}\n"
        "👥 Group: {groups} ခု\n"
        "📊 Monthly records: {submissions} ခု\n"
        "⏰ Yangon Time: {cleared_at}\n\n"
        "Group အားလုံး၏ Monthly Total Data ကို Database မှ ရှင်းလင်းပြီးပါပြီ။"
    ),
    "monthly_total_auto_clear_failed": (
        "❌ Monthly Total Auto Clear မအောင်မြင်ပါ။\n\n"
        "ရှင်းလင်းရမည့် လ: {month}\n"
        "Database connection / operation ကို စစ်ဆေးပေးပါ။"
    ),
    "monthly_all_clear_button": "Monthly All Clear Data",
    "total_plus_button": "Total Plus",
    "clear_data_button": "Clear Data",
    "reset_plus_button": "Reset Plus",
    "clear_all_button": "Clear All",
    "reset_plus_all_button": "Reset Plus All",
    "number_words_button": "Numbers to Words Converter",
    "reply_button_invalid": "❌ Button အမည်ကို တစ်ကြောင်းတည်းဖြင့် စာလုံး 1–64 လုံးအတွင်း ထည့်ပါ။",
    "reply_button_duplicate": "❌ Reply Keyboard နှင့် Schedule button အမည်များ မတူညီရပါ။",
    # Group-specific schedule system. All user-facing text is configurable in /setmsg.
    "schedule_menu_button": "Schedule",
    "schedule_management_message": "📅 Schedule Management\nManage this group's schedules privately with the bot.",
    "schedule_open_pm_prompt": "📅 Continue this schedule action in the bot's private chat.",
    "schedule_pm_link_invalid": "❌ This schedule link is invalid or expired. Please press Schedule in the original group and try again.",
    "schedule_set_button": "Set Schedule",
    "schedule_remove_button": "Remove Schedule",
    "schedule_button_invalid": "❌ Button အမည်ကို တစ်ကြောင်းတည်းဖြင့် စာလုံး 1–64 လုံးအတွင်း ထည့်ပါ။",
    "schedule_button_duplicate": "❌ Schedule, Set Schedule နှင့် Remove Schedule button အမည်များ မတူညီရပါ။",
    "schedule_group_only": "❌ Schedule စနစ်ကို Group ထဲတွင်သာ အသုံးပြုနိုင်ပါသည်။",
    "schedule_admin_only": "❌ ဤလုပ်ဆောင်ချက်ကို Group Owner or Admins သာ အသုံးပြုနိုင်ပါသည်။",
    "schedule_time_prompt": "⏰ Schedule time ကို HH:MM ပုံစံဖြင့် ရိုက်ပါ (Yangon time):\nဥပမာ: 09:30\n\n(/cancel ဖြင့် ရပ်)",
    "schedule_invalid_time": "❌ HH:MM ပုံစံ မမှန်ပါ (ဥပမာ: 09:30)",
    "schedule_invalid_time_value": "❌ အချိန်မမှန်ပါ။",
    "schedule_message_prompt": "✅ {time} (Yangon)\n\nစာသား Message သို့မဟုတ် Sticker ကို ပေးပို့ပါ:",
    "schedule_type_prompt": "📌 Schedule type ရွေးပါ ({time}):",
    "schedule_once_button": "1️⃣ One-time",
    "schedule_daily_button": "🔁 Every Day",
    "schedule_cancel_button": "❌ Cancel",
    "schedule_cancelled": "❌ Schedule လုပ်ဆောင်ချက်ကို ဖျက်သိမ်းလိုက်ပါသည်။",
    "schedule_missing_data": "❌ Schedule အချက်အလက် မပြည့်စုံပါ။",
    "schedule_save_failed": "❌ MongoDB တွင် schedule သိမ်းဆည်း၍ မရပါ။ ခဏအကြာတွင် ထပ်စမ်းပါ။",
    "schedule_create_failed": "❌ Schedule ကို စတင်သတ်မှတ်၍ မရပါ။ ခဏအကြာတွင် ထပ်စမ်းပါ။",
    "schedule_saved": "✅ Schedule ထည့်ပြီးပါပြီ!\n\n⏰ {fire_label}\n💬 {message}\n👥 {group_name}\n🆔 {schedule_id}",
    "schedule_once_fire_label": "{datetime} (Yangon)",
    "schedule_daily_fire_label": "နေ့တိုင်း {time} (Yangon)",
    "schedule_type_once_label": "One-time",
    "schedule_type_daily_label": "Daily",
    "schedule_remove_prompt": "🗑️ ဤ Group အတွက် ဖျက်လိုသော Schedule ကို ရွေးပါ။",
    "schedule_remove_none": "⏰ ဤ Group တွင် ဖျက်ရန် Schedule မရှိသေးပါ။",
    "schedule_remove_cancel_button": "↩️ Cancel",
    "schedule_remove_cancelled": "❌ Schedule ဖျက်ခြင်းကို ဖျက်သိမ်းလိုက်ပါသည်။",
    "schedule_list_item": "⏰ {time} • {type} • {id}",
    "schedule_remove_confirm": "⚠️ ဤ Schedule ကို ဤ Group မှ ဖယ်ရှားမည်။\n\n⏰ {time}\n🔁 {type}\n💬 {message}\n🆔 {id}\n\nဆက်လုပ်မည်လား?",
    "schedule_delete_button": "Delete",
    "schedule_delete_cancel_button": "Cancel",
    "schedule_delete_success": "✅ Schedule {id} ({time}) ကို ဤ Group မှ ဖယ်ရှားပြီးပါပြီ။",
    "schedule_delete_failed": "❌ Database မှ Schedule ကို မဖျက်နိုင်ပါ။ ခဏအကြာတွင် ထပ်စမ်းပါ။",
    "schedule_not_found": "❌ ဤ Group တွင် ထို Schedule ကို မတွေ့ပါ။",
    "schedule_menu_restored": "📋 Schedule menu ပြန်လည်အသင့်ဖြစ်ပါပြီ။",
    "schedule_lists_prompt": "⏰ ဤ Group ၏ Active Schedules:\n\n",
    "schedule_list_text_item": "{i}. {id} | {type} | {time} | {group_count} group(s)\n   💬 {message}\n\n",
    "schedule_set_command_description": "Set a schedule for this group",
    "schedule_remove_command_description": "Remove a schedule from this group",
    "schedule_list_command_description": "List schedules for this group",
    "plus_fmt":          "+{count}",
    "digit_emoji":       "",   # empty = use plain digits
    # Plus / minus reply messages
    "plus_already":      "⚠️ ဤ message အား (+) ပေးပြီးပြီ ဖြစ်ပါသည်။ (+{given_count})",
    "minus_not_data":    "⚠️ ဤ message သည် Deposit data (သို့) (+) မဟုတ်ပါ။",
    "minus_del_entry":   "🗑️ ပယ်ဖျက်လိုက်ပါသည်:\n{entry}",
    "minus_del_plus":    "🗑️ +{given_count} ကို ပယ်ဖျက်လိုက်ပါသည်။",
    # Total plus display
    "total_plus_header": "📊 Plus Counter",
    "total_plus_row":    "  {i}. {name} → +{count}",
    "total_plus_grand":  "Total = {grand_total}",
    # 打枪 / သာချန်း reply
    "daqiang_reply":     "{username_value}\n\n{sender_mention} ဒီ client ကို သင့်ဘက်မှာ မှတ်သားထားဖို့ မမေ့ပါနဲ့",
    # Green alert
    "green_alert":       "ဒီနေ့ Green ပေးပို့သည်မှာ {count} ယောက် ရှိပါပြီ။\n\nTarget ပြည့်ချင်ရင် လူကောင်းရှာဖို့ အကြံပြုပါသည်။",
    # Scheduled admin notification
    "auto_clear": (
        "🤖 <b>Auto Clear ပြုလုပ်ပြီးပါပြီ</b>\n\n"
        "⏰ မနက် 07:00 (Yangon)\n"
        "🗑️ Shift: <b>{prev_key}</b> data ရှင်းပြီးပါပြီ\n"
        "📊 {cleared_count} group(s) cleared"
    ),
    # Numbers to words converter
    "number_words_prompt": (
        "ဤ Bot ကိုအသုံးပြု၍ Number to Words Converter လုပ်ဆောင်နိုင်ပါသည်။\n\n"
        "အောက်ပါ button ကိုနှိပ်၍ အသုံးပြုပါ။"
    ),
}


def _is_owner(user_id: int) -> bool:
    """Bot owner = OWNER_ID env var (single ID).
    If OWNER_ID is not set, any ADMIN_ID can use /setmsg."""
    env = os.getenv("OWNER_ID", "").strip()
    if env.isdigit():
        return user_id == int(env)
    return user_id in ADMIN_IDS


def _is_owner_or_admin(user_id: int) -> bool:
    """Allow both the configured owner and every configured admin."""
    return user_id in ADMIN_IDS or _is_owner(user_id)


DEFAULT_PLUS_REACTION = {
    "type": "emoji",
    "emoji": "👍",
    "display": "👍",
}


def _get_plus_reaction(bot_data: dict) -> dict:
    """Return the configured reaction, falling back to a normal thumbs-up."""
    stored = bot_data.get("plus_reaction")
    if not isinstance(stored, dict):
        return dict(DEFAULT_PLUS_REACTION)

    reaction_type = stored.get("type")
    if reaction_type == "custom_emoji" and stored.get("custom_emoji_id"):
        config = {
            "type": "custom_emoji",
            "custom_emoji_id": str(stored["custom_emoji_id"]),
            "display": stored.get("display") or "✨",
        }
        if stored.get("display_entities"):
            config["display_entities"] = stored["display_entities"]
        return config
    if reaction_type == "emoji" and stored.get("emoji"):
        return {
            "type": "emoji",
            "emoji": str(stored["emoji"]),
            "display": stored.get("display") or str(stored["emoji"]),
        }
    return dict(DEFAULT_PLUS_REACTION)


def _build_plus_reaction(bot_data: dict):
    """Build the Telegram reaction object from the saved config."""
    config = _get_plus_reaction(bot_data)
    if config["type"] == "custom_emoji":
        return ReactionTypeCustomEmoji(
            custom_emoji_id=config["custom_emoji_id"]
        )
    return ReactionTypeEmoji(emoji=config["emoji"])


async def _set_plus_message_reaction(
    bot, chat_id: int, message_id: int, bot_data: dict
) -> None:
    """Apply the configured reaction without breaking the counter flow."""
    config = _get_plus_reaction(bot_data)
    try:
        await bot.set_message_reaction(
            chat_id=chat_id,
            message_id=message_id,
            reaction=[_build_plus_reaction(bot_data)],
            is_big=False,
        )
    except Exception as exc:
        logging.warning(
            "Could not set plus reaction for %s/%s: %s",
            chat_id,
            message_id,
            exc,
        )
        if config["type"] == "custom_emoji":
            try:
                await bot.set_message_reaction(
                    chat_id=chat_id,
                    message_id=message_id,
                    reaction=[ReactionTypeEmoji(
                        emoji=DEFAULT_PLUS_REACTION["emoji"]
                    )],
                    is_big=False,
                )
                logging.warning(
                    "Custom plus reaction was rejected for %s/%s; "
                    "default reaction was applied instead",
                    chat_id,
                    message_id,
                )
            except Exception as fallback_exc:
                logging.warning(
                    "Could not apply default plus reaction fallback for %s/%s: %s",
                    chat_id,
                    message_id,
                    fallback_exc,
                )


async def _remove_plus_message_reaction(bot, chat_id: int, message_id: int) -> None:
    """Remove the bot's reaction from a message."""
    try:
        await bot.set_message_reaction(
            chat_id=chat_id,
            message_id=message_id,
            reaction=[],
        )
    except Exception as exc:
        logging.warning(
            "Could not remove plus reaction for %s/%s: %s",
            chat_id,
            message_id,
            exc,
        )


def _get_custom_msgs(bot_data: dict) -> dict:
    return bot_data.setdefault("custom_msgs", {})


def _normalize_schedule_keyboard_text(text: str, limit: int = 64) -> str:
    """Return a Telegram-safe single-line keyboard label."""
    normalized = " ".join(str(text or "").split()).strip()
    return normalized[:limit]


_SCHEDULE_ACTION_BUTTON_KEYS = {
    "schedule_menu_button",
    "schedule_set_button",
    "schedule_remove_button",
    "schedule_once_button",
    "schedule_daily_button",
    "schedule_cancel_button",
    "schedule_remove_cancel_button",
    "schedule_delete_button",
    "schedule_delete_cancel_button",
}
_REPLY_KEYBOARD_BUTTON_KEYS = {
    "showdata_button",
    "deposit_report_button",
    "monthly_total_button",
    "monthly_all_clear_button",
    "total_plus_button",
    "clear_data_button",
    "reset_plus_button",
    "clear_all_button",
    "reset_plus_all_button",
    "number_words_button",
}
_MONTHLY_TOTAL_INLINE_BUTTON_KEYS = {
    "monthly_total_clear_button",
    "monthly_total_confirm_button",
    "monthly_total_cancel_button",
}
_CUSTOM_KEYBOARD_BUTTON_KEYS = (
    _SCHEDULE_ACTION_BUTTON_KEYS
    | _REPLY_KEYBOARD_BUTTON_KEYS
    | _MONTHLY_TOTAL_INLINE_BUTTON_KEYS
)


def _schedule_keyboard_label(bot_data: dict, key: str) -> str:
    """Get a bounded schedule button label, excluding a custom emoji rendered as an icon."""
    label = get_msg(bot_data, key)
    if key in _CUSTOM_KEYBOARD_BUTTON_KEYS:
        stored = _get_custom_msgs(bot_data).get(key, {})
        entity, custom_emoji_id = _first_custom_emoji_entity(
            stored.get("entities") or []
        )
        if entity and custom_emoji_id:
            label = _remove_entity_from_text(label, entity).strip()
    label = _normalize_schedule_keyboard_text(label)
    return label or _normalize_schedule_keyboard_text(DEFAULT_MSGS.get(key, key))


def _schedule_keyboard_button(
    bot_data: dict,
    key: str,
    *,
    callback_data: str | None = None,
    style: str | None = None,
):
    """Build a schedule button with the stored Premium custom emoji as its icon."""
    kwargs = {}
    if style:
        kwargs["style"] = style
    if key in _CUSTOM_KEYBOARD_BUTTON_KEYS:
        custom_emoji_id = _get_first_custom_emoji_id(bot_data, key)
        if custom_emoji_id:
            kwargs["icon_custom_emoji_id"] = custom_emoji_id
    label = _schedule_keyboard_label(bot_data, key)
    if callback_data is not None:
        return InlineKeyboardButton(
            label,
            callback_data=callback_data,
            **kwargs,
        )
    return KeyboardButton(label, **kwargs)


def _schedule_keyboard_labels(bot_data: dict, key: str) -> set[str]:
    """Current, raw legacy, and aliased labels keep old reply keyboards usable."""
    labels = {_schedule_keyboard_label(bot_data, key)}
    raw_label = _normalize_schedule_keyboard_text(get_msg(bot_data, key))
    if raw_label:
        labels.add(raw_label)
    aliases = bot_data.get("schedule_button_aliases", {}).get(key, [])
    labels.update(
        _normalize_schedule_keyboard_text(label)
        for label in aliases
        if _normalize_schedule_keyboard_text(label)
    )
    return labels


def _remember_schedule_button_alias(bot_data: dict, key: str) -> None:
    """Keep both the old rendered label and legacy raw label routable after edits."""
    aliases_by_key = bot_data.setdefault("schedule_button_aliases", {})
    aliases = aliases_by_key.setdefault(key, [])
    old_labels = {
        _schedule_keyboard_label(bot_data, key),
        _normalize_schedule_keyboard_text(get_msg(bot_data, key)),
    }
    for old_label in old_labels:
        if old_label and old_label not in aliases:
            aliases.append(old_label)
    aliases_by_key[key] = aliases[-20:]


def _get_first_custom_emoji_id(bot_data: dict, key: str) -> str | None:
    """Return the first stored custom emoji ID for a configurable message."""
    stored = _get_custom_msgs(bot_data).get(key, {})
    for entity in sorted(
        stored.get("entities") or [],
        key=lambda item: item.get("offset", 0),
    ):
        if entity.get("type") != "custom_emoji":
            continue
        custom_emoji_id = (
            entity.get("custom_emoji_id") or entity.get("customEmojiId")
        )
        if custom_emoji_id:
            return str(custom_emoji_id)
    return None


def _first_custom_emoji_entity(entities_raw):
    """Return the first custom-emoji entity from a Telegram entity list."""
    for entity in sorted(
        entities_raw or [],
        key=lambda item: item.get("offset", 0),
    ):
        if entity.get("type") != "custom_emoji":
            continue
        custom_emoji_id = (
            entity.get("custom_emoji_id") or entity.get("customEmojiId")
        )
        if custom_emoji_id:
            return entity, str(custom_emoji_id)
    return None, None


def _remove_entity_from_text(text: str, entity: dict) -> str:
    """Remove one Telegram UTF-16-offset entity from text."""
    offset = int(entity.get("offset", 0))
    length = int(entity.get("length", 0))
    if length <= 0:
        return text

    encoded = text.encode("utf-16-le")
    start = offset * 2
    end = start + length * 2
    try:
        return (encoded[:start] + encoded[end:]).decode("utf-16-le")
    except (UnicodeDecodeError, ValueError):
        return text


def _shift_entities_left(entities_raw, utf16_units: int):
    """Shift Telegram entity offsets after removing a leading text prefix."""
    if not entities_raw or not utf16_units:
        return entities_raw
    shifted = []
    for entity in entities_raw:
        item = dict(entity)
        item["offset"] = max(0, int(item.get("offset", 0)) - utf16_units)
        shifted.append(item)
    return shifted


def _extract_plus_reaction_config(message) -> dict | None:
    """Read a normal or custom emoji sent by an admin as a reaction setting."""
    raw_text = message.text or message.caption or ""
    text = raw_text.strip()
    entities = message.entities or message.caption_entities or []
    entities_raw = []
    for entity in entities:
        try:
            entity_dict = entity.to_dict()
        except Exception:
            entity_dict = {
                "type": getattr(entity, "type", ""),
                "offset": getattr(entity, "offset", 0),
                "length": getattr(entity, "length", 0),
                "custom_emoji_id": getattr(entity, "custom_emoji_id", None),
            }
        if entity_dict:
            entities_raw.append(entity_dict)

    entity, custom_emoji_id = _first_custom_emoji_entity(entities_raw)
    if custom_emoji_id:
        remaining = _remove_entity_from_text(raw_text, entity).strip()
        if remaining:
            return None
        return {
            "type": "custom_emoji",
            "custom_emoji_id": custom_emoji_id,
            "display": text or "✨",
            "display_entities": [entity],
        }

    if not text or "\n" in text or len(text) > 16 or len(text.split()) != 1:
        return None
    return {
        "type": "emoji",
        "emoji": text,
        "display": text,
    }


async def plus_reaction_start(update: Update, context: CallbackContext) -> int:
    """Start the admin flow for choosing the reaction used by + replies."""
    user = update.effective_user
    if not user or not _is_owner_or_admin(user.id):
        return ConversationHandler.END

    current = _get_plus_reaction(context.application.bot_data)
    await update.message.reply_text(
        "⚙️ Plus counter reaction သတ်မှတ်ခြင်း\n\n"
        f"လက်ရှိ reaction: {current['display']}\n\n"
        "အသုံးပြုလိုသော emoji တစ်ခုတည်းကို message အဖြစ် ပို့ပါ။\n"
        "Telegram Premium animated emoji ကို တိုက်ရိုက်ပို့လျှင် ID မရိုက်ဘဲ သိမ်းပေးမည်။\n\n"
        "/reset — 👍 default ပြန်ထား\n"
        "/cancel — မပြောင်းဘဲ ထွက်မည်",
    )
    return PLUS_REACTION_AWAIT


async def plus_reaction_receive(update: Update, context: CallbackContext) -> int:
    """Save the emoji/custom emoji sent by an admin."""
    msg = update.message
    if not msg:
        return PLUS_REACTION_AWAIT

    text = (msg.text or "").strip()
    if text in ("/cancel", "cancel"):
        await msg.reply_text("❌ Plus reaction ပြောင်းလဲမှုကို cancel လုပ်လိုက်ပါပြီ။")
        return ConversationHandler.END

    bot_data = context.application.bot_data
    if text == "/reset":
        bot_data.pop("plus_reaction", None)
        if context.application.persistence:
            await context.application.persistence.flush()
        save_bot_config_to_mongo(bot_data)
        await msg.reply_text(
            f"✅ Plus reaction ကို default {DEFAULT_PLUS_REACTION['display']} သို့ ပြန်ထားပြီးပါပြီ။"
        )
        return ConversationHandler.END

    config = _extract_plus_reaction_config(msg)
    if config is None:
        await msg.reply_text(
            "❌ Emoji တစ်ခုတည်းကိုသာ ပို့ပါ။\n"
            "Custom animated emoji ကို Telegram emoji keyboard မှ တိုက်ရိုက်ပို့နိုင်ပါသည်။"
        )
        return PLUS_REACTION_AWAIT

    bot_data["plus_reaction"] = config
    if context.application.persistence:
        await context.application.persistence.flush()
    save_bot_config_to_mongo(bot_data)
    confirmation_text, confirmation_entities = _plus_reaction_confirmation(config)
    if confirmation_entities:
        await msg.reply_text(
            confirmation_text,
            entities=confirmation_entities,
        )
    else:
        await msg.reply_text(confirmation_text)
    return ConversationHandler.END


async def plus_reaction_cancel(update: Update, context: CallbackContext) -> int:
    if update.message:
        await update.message.reply_text(
            "❌ Plus reaction ပြောင်းလဲမှုကို cancel လုပ်လိုက်ပါပြီ။"
        )
    return ConversationHandler.END


def _start_button_markup(button: dict) -> InlineKeyboardButton:
    """Build a start-menu URL button, including its optional custom icon."""
    custom_emoji_id = (
        button.get("icon_custom_emoji_id")
        or button.get("custom_emoji_id")
        or button.get("customEmojiId")
    )
    kwargs = {"url": button["url"]}
    if custom_emoji_id:
        kwargs["icon_custom_emoji_id"] = str(custom_emoji_id)
    # Telegram supports coloured inline button styles. Existing buttons
    # default to success so buttons created before this change are styled too.
    button_style = button.get("style") or "success"
    if button_style in {"primary", "success"}:
        kwargs["style"] = button_style
    return InlineKeyboardButton(button["text"], **kwargs)


def get_msg(bot_data: dict, key: str, **fmt) -> str:
    """Return owner-customised message, falling back to DEFAULT_MSGS."""
    stored = _get_custom_msgs(bot_data).get(key, {})
    text = stored.get("text") or DEFAULT_MSGS.get(key, "")
    return _safe_substitute(text, **fmt) if fmt else text


def _public_bot_commands() -> list[BotCommand]:
    return [
        BotCommand("start", "Bot စတင် / Menu ဖွင့်"),
        BotCommand("menu", "Main menu"),
        BotCommand("showdata", "ယနေ့ data ကြည့်"),
        BotCommand("cleardata", "ယနေ့ data ဖျက်"),
        BotCommand("form", "Report template"),
        BotCommand("total_plus", "Plus counter ကြည့်"),
        BotCommand("reset_plus", "Plus counter ရှင်း"),
        BotCommand("feedback", "Admin ထံ မှတ်ချက်"),
    ]


def _admin_bot_commands() -> list[BotCommand]:
    """Commands available in the configured owner's and admins' private menus."""
    return _public_bot_commands() + [
        BotCommand("setmsg", "Customize bot messages (Owner/Admin only)"),
        BotCommand("stats", "Bot stats (Admin)"),
        BotCommand("listusers", "User list (Admin)"),
        BotCommand("listgroups", "Group list (Admin)"),
        BotCommand("allschedules", "Global Schedule overview (Admin PM)"),
        BotCommand("admin", "Admin panel (Admin)"),
        BotCommand("clearall", "Clear all data (Admin PM)"),
        BotCommand("resetplusall", "Reset all plus counters (Admin PM)"),
    ]


def _admin_command_menu_ids() -> list[int]:
    """Return configured admins plus OWNER_ID, without duplicate menu writes."""
    ids = {int(user_id) for user_id in ADMIN_IDS}
    owner_id = os.getenv("OWNER_ID", "").strip()
    if owner_id.isdigit():
        ids.add(int(owner_id))
    return sorted(ids)


def _group_bot_commands(bot_data: dict) -> list[BotCommand]:
    def description(key: str) -> str:
        value = " ".join(get_msg(bot_data, key).split())[:256]
        return value or DEFAULT_MSGS[key]

    return _public_bot_commands() + [
        BotCommand("setschedule", description("schedule_set_command_description")),
        BotCommand("removeschedule", description("schedule_remove_command_description")),
        BotCommand("listschedules", description("schedule_list_command_description")),
    ]


async def _refresh_group_schedule_commands(bot, bot_data: dict) -> None:
    try:
        await bot.set_my_commands(
            _group_bot_commands(bot_data),
            scope=BotCommandScopeAllGroupChats(),
        )
    except Exception as exc:
        logging.warning("Could not update group schedule command menu: %s", exc)


def _confirmation_button(bot_data: dict, key: str, callback_data: str,
                         style: str) -> InlineKeyboardButton:
    """Build a customisable confirmation button with an optional animated icon.

    Telegram buttons accept one custom emoji icon, not message entities. Move
    the first custom emoji from the configured button text into the icon field
    so its visible glyph is not duplicated in the label.
    """
    label = get_msg(bot_data, key)
    kwargs = {"callback_data": callback_data, "style": style}
    stored = _get_custom_msgs(bot_data).get(key, {})
    custom_emoji_entity, custom_emoji_id = _first_custom_emoji_entity(
        stored.get("entities") or []
    )
    if custom_emoji_id:
        kwargs["icon_custom_emoji_id"] = custom_emoji_id
        if custom_emoji_entity:
            label = _remove_entity_from_text(label, custom_emoji_entity).strip()

        # Keep the default symbols out of the text when the icon is rendered
        # separately by Telegram. Custom text without these prefixes is intact.
        prefix = {"confirm_button": "✅ ", "cancel_button": "❌ "}.get(key, "")
        if prefix and label.startswith(prefix):
            label = label[len(prefix):].lstrip()

        # Telegram requires non-empty button text, even if the chosen custom
        # emoji was the entire configured label.
        if not label:
            label = {"confirm_button": "Confirm", "cancel_button": "Cancel"}.get(
                key, "Continue"
            )
    return InlineKeyboardButton(label, **kwargs)


def _get_form_message_payload(bot_data: dict) -> tuple[str, list | None]:
    """Return the complete /form message and its stored Telegram entities.

    Older configurations stored only the intro and relied on REPORT_TEMPLATE
    being appended by the command. New /setmsg configurations store the
    complete form, so both formats remain compatible across deployments.
    """
    stored = _get_custom_msgs(bot_data).get("form", {})
    text = stored.get("text") or DEFAULT_MSGS.get("form", "")
    entities = stored.get("entities")
    if not stored.get("includes_template"):
        text += REPORT_TEMPLATE
    return text, entities


def _build_entities(entities_raw: list):
    """Construct MessageEntity objects directly from stored dicts.

    Uses the constructor (no bot reference needed) so custom_emoji
    entities are built correctly without requiring a live Bot instance.
    Handles both snake_case and camelCase dict keys produced by to_dict().
    """
    result = []
    for e in entities_raw:
        try:
            result.append(MessageEntity(
                type=e.get("type", ""),
                offset=int(e.get("offset", 0)),
                length=int(e.get("length", 0)),
                url=e.get("url"),
                language=e.get("language"),
                # to_dict() may store as snake_case or camelCase
                custom_emoji_id=(
                    e.get("custom_emoji_id") or e.get("customEmojiId")
                ),
            ))
        except Exception:
            pass
    return result or None


def _plus_reaction_confirmation(config: dict) -> tuple[str, list | None]:
    """Build a confirmation while preserving a custom emoji entity."""
    prefix = "✅ Plus counter reaction သတ်မှတ်ပြီးပါပြီ: "
    text = prefix + config.get("display", "")
    entities_raw = config.get("display_entities") or []
    if not entities_raw:
        return text, None

    prefix_units = len(prefix.encode("utf-16-le")) // 2
    shifted = []
    for entity in entities_raw:
        item = dict(entity)
        item["offset"] = int(item.get("offset", 0)) + prefix_units
        shifted.append(item)
    return text, _build_entities(shifted)




# ============================================================
# TELEGRAM ARTICLE / RICH MESSAGE SUPPORT FOR /setmsg
# ============================================================

_RICH_MESSAGE_TEXT_FIELDS = {
    "text", "expression", "summary", "caption", "credit", "label", "value",
}
_RICH_INPUT_BLOCK_TYPES = {
    "paragraph": {"text"},
    "heading": {"text", "size"},
    "pre": {"text", "language"},
    "footer": {"text"},
    "divider": set(),
    "mathematical_expression": {"expression"},
    "anchor": {"name"},
    "list": {"items"},
    "blockquote": {"blocks", "credit"},
    "expandable_blockquote": {"text", "credit"},
    "pullquote": {"text", "credit"},
    "collage": {"blocks", "caption"},
    "slideshow": {"blocks", "caption"},
    "table": {"cells", "is_bordered", "is_striped", "is_compact", "caption"},
    "details": {"summary", "blocks", "is_open"},
    "map": {"location", "zoom", "width", "height", "caption"},
    "buttons": {"buttons", "align"},
}
_RICH_INPUT_MEDIA_BLOCKS = {
    "photo": "photo",
    "animation": "animation",
    "audio": "audio",
    "document": "document",
    "video": "video",
    "voice_note": "voice_note",
}
_RICH_MESSAGE_MAX_BYTES = 1_500_000
_RICH_MESSAGE_MAX_BLOCKS = 500
_RICH_MESSAGE_MAX_DEPTH = 16
_RICH_TEXT_ONLY_KEYS = (
    _CUSTOM_KEYBOARD_BUTTON_KEYS
    | {
        "confirm_button", "cancel_button", "number_words_link",
        "digit_emoji", "plus_reaction",
        "schedule_set_command_description",
        "schedule_remove_command_description",
        "schedule_list_command_description",
        "schedule_admin_only",
        "schedule_once_fire_label",
        "schedule_daily_fire_label",
        "schedule_type_once_label",
        "schedule_type_daily_label",
        "schedule_list_item",
        "schedule_list_text_item",
        "plus_fmt",
        "total_plus_header",
        "total_plus_row",
        "total_plus_grand",
        # Monthly Total row fragments and callback alerts cannot render Articles.
        "monthly_total_row",
        "monthly_total_empty",
        "monthly_total_warning",
        "monthly_total_group_only",
        "monthly_total_db_error",
        "monthly_total_admin_only",
        "monthly_total_no_data",
        "monthly_total_expired",
    }
)


def _incoming_rich_message(message) -> dict | None:
    """Read Message.rich_message from PTB's read-only unknown-field mapping."""
    raw_kwargs = getattr(message, "api_kwargs", None)
    if not isinstance(raw_kwargs, Mapping):
        return None
    value = raw_kwargs.get("rich_message")
    if isinstance(value, Mapping):
        return dict(value)
    return None


def _copy_rich_json(value, depth: int = 0):
    """Copy JSON-safe rich content and guard against malformed nesting."""
    if depth > _RICH_MESSAGE_MAX_DEPTH + 4:
        raise ValueError("Article content has too many nested levels")
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        if len(value) > _RICH_MESSAGE_MAX_BLOCKS:
            raise ValueError("Article content contains too many items")
        return [_copy_rich_json(item, depth + 1) for item in value]
    if isinstance(value, dict):
        if len(value) > 100:
            raise ValueError("Article content contains an oversized object")
        return {
            str(key): _copy_rich_json(item, depth + 1)
            for key, item in value.items()
            if isinstance(key, str)
        }
    raise ValueError("Article contains a non-JSON value")


def _rich_text_character_count(value, parent_key: str | None = None) -> int:
    """Count user-visible Article text, leaving URLs and file IDs out."""
    if isinstance(value, str):
        return len(value) if parent_key in _RICH_MESSAGE_TEXT_FIELDS else 0
    if isinstance(value, list):
        return sum(_rich_text_character_count(item, parent_key) for item in value)
    if isinstance(value, dict):
        return sum(
            _rich_text_character_count(item, str(key))
            for key, item in value.items()
        )
    return 0


def _rich_media_file_id(media_value, media_kind: str) -> str:
    """Select a reusable file_id from media echoed back by Telegram."""
    candidates = media_value if isinstance(media_value, list) else [media_value]
    choices = [
        item for item in candidates
        if isinstance(item, dict)
        and isinstance(item.get("file_id"), str)
        and item.get("file_id")
    ]
    if not choices:
        raise ValueError(f"Article {media_kind} block has no reusable file_id")
    if media_kind == "photo":
        selected = max(
            choices,
            key=lambda item: int(item.get("width", 0) or 0)
            * int(item.get("height", 0) or 0),
        )
    else:
        selected = choices[0]
    return selected["file_id"]


def _normalize_rich_block(block: dict, counter: list[int], depth: int = 0) -> dict:
    """Convert a received RichBlock to a valid InputRichBlock."""
    if depth > _RICH_MESSAGE_MAX_DEPTH:
        raise ValueError("Article content exceeds Telegram's nesting limit")
    if not isinstance(block, dict):
        raise ValueError("Article contains a malformed content block")
    counter[0] += 1
    if counter[0] > _RICH_MESSAGE_MAX_BLOCKS:
        raise ValueError("Article contains too many content blocks")

    block_type = block.get("type")
    if not isinstance(block_type, str):
        raise ValueError("Article contains an untyped content block")

    if block_type in _RICH_INPUT_MEDIA_BLOCKS:
        file_id = _rich_media_file_id(block.get(block_type), block_type)
        media = {"type": block_type, "media": file_id}
        if block.get("has_spoiler") is True and block_type in {
            "photo", "video", "animation"
        }:
            media["has_spoiler"] = True
        normalized = {"type": block_type, block_type: media}
        if "caption" in block:
            normalized["caption"] = _copy_rich_json(block["caption"])
        return normalized

    if block_type not in _RICH_INPUT_BLOCK_TYPES:
        raise ValueError(f"Unsupported Article block type: {block_type}")

    allowed = _RICH_INPUT_BLOCK_TYPES[block_type]
    normalized = {"type": block_type}

    if block_type in {"collage", "slideshow", "blockquote", "details"}:
        children = block.get("blocks", [])
        if not isinstance(children, list):
            raise ValueError("Article contains a malformed nested block list")
        normalized["blocks"] = [
            _normalize_rich_block(child, counter, depth + 1)
            for child in children
        ]
        for key in allowed - {"blocks", "type"}:
            if key in block:
                normalized[key] = _copy_rich_json(block[key])
        return normalized

    if block_type == "list":
        items = block.get("items", [])
        if not isinstance(items, list):
            raise ValueError("Article contains a malformed list")
        normalized_items = []
        for raw_item in items:
            if not isinstance(raw_item, dict) or not isinstance(raw_item.get("blocks", []), list):
                raise ValueError("Article contains a malformed list item")
            item_blocks = []
            label = raw_item.get("label")
            # RichBlockListItem.label is output-only; retain it as a paragraph.
            if isinstance(label, str) and label:
                counter[0] += 1
                if counter[0] > _RICH_MESSAGE_MAX_BLOCKS:
                    raise ValueError("Article contains too many content blocks")
                item_blocks.append({"type": "paragraph", "text": label})
            item_blocks.extend(
                _normalize_rich_block(child, counter, depth + 1)
                for child in raw_item.get("blocks", [])
            )
            item = {"blocks": item_blocks}
            for key in ("has_checkbox", "is_checked", "value", "type"):
                if key in raw_item:
                    item[key] = _copy_rich_json(raw_item[key])
            normalized_items.append(item)
        normalized["items"] = normalized_items
        return normalized

    if block_type == "table":
        raw_rows = block.get("cells", [])
        if not isinstance(raw_rows, list):
            raise ValueError("Article table is malformed")
        if any(not isinstance(row, list) or len(row) > 20 for row in raw_rows):
            raise ValueError("Article tables may have at most 20 columns")
        normalized_rows = []
        for raw_row in raw_rows:
            if not isinstance(raw_row, list):
                raise ValueError("Article table row is malformed")
            row = []
            for cell in raw_row:
                if not isinstance(cell, dict):
                    raise ValueError("Article table cell is malformed")
                row.append({
                    key: _copy_rich_json(value)
                    for key, value in cell.items()
                    if key in {"text", "is_header", "colspan", "rowspan", "align", "valign"}
                })
            normalized_rows.append(row)
        normalized["cells"] = normalized_rows
        for key in allowed - {"cells", "type"}:
            if key in block:
                normalized[key] = _copy_rich_json(block[key])
        return normalized

    if block_type == "buttons":
        raw_buttons = block.get("buttons", [])
        if not isinstance(raw_buttons, list) or not 1 <= len(raw_buttons) <= 8:
            raise ValueError("Article button rows must contain 1-8 buttons")
        button_fields = {
            "text", "style", "url", "callback_data", "web_app", "login_url",
            "switch_inline_query", "switch_inline_query_current_chat",
            "switch_inline_query_chosen_chat", "copy_text", "disabled",
            "icon_custom_emoji_id",
        }
        buttons = []
        for raw_button in raw_buttons:
            if not isinstance(raw_button, dict):
                raise ValueError("Article contains a malformed rich button")
            buttons.append({
                key: _copy_rich_json(value)
                for key, value in raw_button.items()
                if key in button_fields
            })
        normalized["buttons"] = buttons
        if "align" in block:
            normalized["align"] = _copy_rich_json(block["align"])
        return normalized

    for key in allowed:
        if key not in block:
            continue
        if key == "location":
            location = block[key]
            if not isinstance(location, dict) or not {
                "latitude", "longitude"
            }.issubset(location):
                raise ValueError("Article map block is missing coordinates")
            normalized[key] = {
                "latitude": location["latitude"],
                "longitude": location["longitude"],
            }
        else:
            normalized[key] = _copy_rich_json(block[key])
    return normalized


def _normalize_rich_message_for_input(raw_rich_message: dict) -> dict:
    """Validate and convert a received Article to an outgoing rich-message payload."""
    if not isinstance(raw_rich_message, Mapping):
        raise ValueError("Article content is missing")
    raw_rich_message = dict(raw_rich_message)
    try:
        raw_size = len(json.dumps(
            raw_rich_message, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Article content is not valid JSON") from exc
    if raw_size > _RICH_MESSAGE_MAX_BYTES:
        raise ValueError("Article content is too large to save safely")

    raw_blocks = raw_rich_message.get("blocks")
    if not isinstance(raw_blocks, list) or not raw_blocks:
        raise ValueError("Article has no supported content blocks")
    if _rich_text_character_count(raw_rich_message) > 32768:
        raise ValueError("Article text exceeds Telegram's 32,768-character limit")
    counter = [0]
    output = {
        "blocks": [
            _normalize_rich_block(block, counter)
            for block in raw_blocks
        ]
    }
    if raw_rich_message.get("is_rtl") is True:
        output["is_rtl"] = True
    return output


def _replace_rich_placeholders(value, fmt: dict, parent_key: str | None = None):
    """Replace known placeholders only inside text values, never URLs/file IDs."""
    if isinstance(value, str):
        return (
            _safe_substitute(value, **fmt)
            if parent_key in _RICH_MESSAGE_TEXT_FIELDS else value
        )
    if isinstance(value, list):
        return [_replace_rich_placeholders(item, fmt, parent_key) for item in value]
    if isinstance(value, dict):
        return {
            key: _replace_rich_placeholders(item, fmt, key)
            for key, item in value.items()
        }
    return value


def _rich_message_plain_text(rich_message: dict, limit: int = 1000) -> str:
    """Create a safe preview for current-message prompts and old helpers."""
    fragments = []

    def visit(value, key=None):
        if isinstance(value, str):
            if key in _RICH_MESSAGE_TEXT_FIELDS and value.strip():
                fragments.append(value.strip())
        elif isinstance(value, list):
            for item in value:
                visit(item, key)
        elif isinstance(value, dict):
            for child_key, child in value.items():
                visit(child, child_key)

    visit(rich_message.get("blocks", []), "blocks")
    return " ".join(" ".join(fragments).split())[:limit]


def _prepare_stored_rich_message(
    stored: dict, fmt: dict | None = None, suffix: str = ""
) -> dict | None:
    """Copy saved Article content and apply runtime placeholders to text only."""
    raw = stored.get("rich_message") if isinstance(stored, dict) else None
    if not isinstance(raw, dict) or not isinstance(raw.get("blocks"), list):
        return None
    try:
        rich = _copy_rich_json(_replace_rich_placeholders(raw, fmt or {}))
        if suffix:
            if len(rich["blocks"]) >= _RICH_MESSAGE_MAX_BLOCKS:
                raise ValueError("Article has no room for the appended text")
            rich["blocks"].append({"type": "paragraph", "text": suffix})
        return rich if rich.get("blocks") else None
    except (TypeError, ValueError) as exc:
        logging.warning("Stored Article is invalid; using text fallback: %s", exc)
        return None


async def _send_rich_message_reply(target_message, rich_message: dict, reply_markup=None):
    """Send a saved Article as a reply using PTB's raw Bot API request."""
    bot = target_message.get_bot()
    payload = {"chat_id": target_message.chat_id, "rich_message": rich_message}
    thread_id = getattr(target_message, "message_thread_id", None)
    if thread_id is not None:
        payload["message_thread_id"] = thread_id
    chat = getattr(target_message, "chat", None)
    if (
        chat is not None
        and getattr(chat, "type", None) in {"group", "supergroup"}
        and getattr(target_message, "message_id", None) is not None
    ):
        payload["reply_parameters"] = {"message_id": target_message.message_id}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    await bot.do_api_request(
        endpoint="send_rich_message", api_kwargs=payload, return_type=Message
    )


async def _send_rich_message_to_chat(bot, chat_id: int, rich_message: dict, reply_markup=None):
    """Send a saved Article to a chat."""
    payload = {"chat_id": chat_id, "rich_message": rich_message}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    await bot.do_api_request(
        endpoint="send_rich_message", api_kwargs=payload, return_type=Message
    )


async def _edit_rich_message(query, rich_message: dict, reply_markup=None):
    """Edit a message into Article format using the Bot API rich_message field."""
    payload = {"rich_message": rich_message}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    if getattr(query, "inline_message_id", None):
        payload["inline_message_id"] = query.inline_message_id
    else:
        message = getattr(query, "message", None)
        if message is None:
            raise ValueError("The target message is unavailable for rich editing")
        payload["chat_id"] = message.chat_id
        payload["message_id"] = message.message_id
    await query.get_bot().do_api_request(
        endpoint="edit_message_text", api_kwargs=payload
    )


async def _reply_custom(target_message, bot_data: dict, key: str,
                        reply_markup=None, parse_mode=None, suffix="",
                        **fmt):
    """Reply with a customisable message, preserving premium-emoji entities.

    Entity offsets are adjusted automatically when format placeholders
    (e.g. {today}, {name}) change the text length.
    """
    stored = _get_custom_msgs(bot_data).get(key, {})
    rich_message = _prepare_stored_rich_message(stored, fmt, suffix)
    if rich_message is not None:
        await _send_rich_message_reply(target_message, rich_message, reply_markup)
        return

    raw_text = stored.get("text") or DEFAULT_MSGS.get(key, "")
    raw_entities = stored.get("entities")

    text, adj_entities_raw = _apply_fmt_and_adjust_entities(raw_text, raw_entities, **fmt)
    text += suffix
    adj_entities_raw = _filter_valid_entities(
        text, adj_entities_raw, message_key=key
    )

    entities = _build_entities(adj_entities_raw) if adj_entities_raw else None

    if entities:
        await target_message.reply_text(text, entities=entities, reply_markup=reply_markup)
    else:
        await target_message.reply_text(text, parse_mode=parse_mode, reply_markup=reply_markup)


async def _send_custom(bot, chat_id: int, bot_data: dict, key: str,
                       parse_mode=None, **fmt):
    """Send a customisable bot notification, preserving emoji entities."""
    stored = _get_custom_msgs(bot_data).get(key, {})
    rich_message = _prepare_stored_rich_message(stored, fmt)
    if rich_message is not None:
        await _send_rich_message_to_chat(bot, chat_id, rich_message)
        return

    raw_text = stored.get("text") or DEFAULT_MSGS.get(key, "")
    raw_entities = stored.get("entities")

    text, adj_entities_raw = _apply_fmt_and_adjust_entities(
        raw_text, raw_entities, **fmt
    )
    adj_entities_raw = _filter_valid_entities(
        text, adj_entities_raw, message_key=key
    )
    entities = _build_entities(adj_entities_raw) if adj_entities_raw else None

    if entities:
        await bot.send_message(chat_id=chat_id, text=text, entities=entities)
    else:
        await bot.send_message(chat_id=chat_id, text=text, parse_mode=parse_mode)


async def _edit_custom(query, bot_data: dict, key: str,
                       reply_markup=None, parse_mode=None, **fmt):
    """Edit a callback message while preserving custom emoji entities.

    This is the edit-message counterpart to _reply_custom. In particular,
    /setmsg stores animated emoji as Telegram MessageEntity metadata; using
    get_msg() alone would keep only the visible text and strip those entities.
    """
    stored = _get_custom_msgs(bot_data).get(key, {})
    rich_message = _prepare_stored_rich_message(stored, fmt)
    if rich_message is not None:
        await _edit_rich_message(query, rich_message, reply_markup)
        return

    raw_text = stored.get("text") or DEFAULT_MSGS.get(key, "")
    raw_entities = stored.get("entities")

    text, adj_entities_raw = _apply_fmt_and_adjust_entities(
        raw_text, raw_entities, **fmt
    )
    adj_entities_raw = _filter_valid_entities(
        text, adj_entities_raw, message_key=key
    )
    entities = _build_entities(adj_entities_raw) if adj_entities_raw else None

    if entities:
        await query.edit_message_text(
            text,
            entities=entities,
            reply_markup=reply_markup,
        )
    else:
        await query.edit_message_text(
            text,
            parse_mode=parse_mode,
            reply_markup=reply_markup,
        )


# ─── /setmsg conversation handlers ───────────────────────────────────────────

def _setmsg_menu_keyboard(
    bot_data: dict,
    user_id: int,
    page: int = 0,
    *,
    include_custom_emoji: bool = True,
) -> tuple[InlineKeyboardMarkup, bool, int, int]:
    """Build one compact /setmsg page so custom-emoji icons fit Telegram limits."""
    labels = list(
        CUSTOM_MSG_LABELS.items()
        if _is_owner(user_id)
        else [("plus_reaction", CUSTOM_MSG_LABELS["plus_reaction"])]
    )
    page_count = max(1, math.ceil(len(labels) / SETMSG_MENU_PAGE_SIZE))
    page = max(0, min(page, page_count - 1))
    start = page * SETMSG_MENU_PAGE_SIZE
    visible_labels = labels[start:start + SETMSG_MENU_PAGE_SIZE]
    keyboard = []
    plain_keyboard = []
    has_custom_emoji_icons = False

    for key, label in visible_labels:
        custom_emoji_id = (
            _get_first_custom_emoji_id(bot_data, key)
            if include_custom_emoji
            else None
        )
        button_label = label
        callback_data = f"setmsg_{key}"
        button_kwargs = {"callback_data": callback_data}
        if custom_emoji_id:
            button_kwargs["icon_custom_emoji_id"] = custom_emoji_id
            has_custom_emoji_icons = True
            if button_label.startswith("✅ "):
                button_label = button_label[2:]

        keyboard.append([InlineKeyboardButton(button_label, **button_kwargs)])
        plain_keyboard.append([
            InlineKeyboardButton(label, callback_data=callback_data)
        ])

    if page_count > 1:
        navigation = []
        if page > 0:
            navigation.append(
                InlineKeyboardButton(
                    "◀️ Previous",
                    callback_data=f"setmsg_page_{page - 1}",
                )
            )
        if page < page_count - 1:
            navigation.append(
                InlineKeyboardButton(
                    "Next ▶️",
                    callback_data=f"setmsg_page_{page + 1}",
                )
            )
        keyboard.append(navigation)
        plain_keyboard.append(navigation)

    cancel_button = InlineKeyboardButton("❌ Cancel", callback_data="setmsg_cancel")
    keyboard.append([cancel_button])
    plain_keyboard.append([cancel_button])
    return (
        InlineKeyboardMarkup(keyboard),
        has_custom_emoji_icons,
        page,
        page_count,
    )


def _setmsg_menu_prompt(page: int, page_count: int) -> str:
    prompt = "✏️ ပြောင်းလဲလိုသော message ကို ရွေးပါ:"
    if page_count > 1:
        prompt += f" (Page {page + 1}/{page_count})"
    return prompt


async def _send_setmsg_menu(
    target_message,
    bot_data: dict,
    user_id: int,
    page: int = 0,
    *,
    edit: bool = False,
) -> None:
    """Render one menu page, with a page-local plain-text fallback if needed."""
    markup, has_icons, page, page_count = _setmsg_menu_keyboard(
        bot_data, user_id, page
    )
    prompt = _setmsg_menu_prompt(page, page_count)
    try:
        if edit:
            await target_message.edit_message_text(prompt, reply_markup=markup)
        else:
            await target_message.reply_text(prompt, reply_markup=markup)
    except BadRequest as exc:
        if not has_icons:
            raise
        logging.warning(
            "Telegram rejected custom emoji icons in /setmsg page %s/%s; "
            "retrying this page without icons: %s",
            page + 1,
            page_count,
            exc,
        )
        plain_markup, _, _, _ = _setmsg_menu_keyboard(
            bot_data, user_id, page, include_custom_emoji=False
        )
        if edit:
            await target_message.edit_message_text(
                prompt, reply_markup=plain_markup
            )
        else:
            await target_message.reply_text(
                prompt, reply_markup=plain_markup
            )


async def setmsg_start(update: Update, context: CallbackContext) -> int:
    user = update.effective_user
    chat = update.effective_chat
    logging.info(
        "Received /setmsg: user_id=%s chat_type=%s",
        user.id if user else None,
        chat.type if chat else None,
    )
    if not user or not _is_owner_or_admin(user.id):
        logging.warning(
            "/setmsg denied: user_id=%s",
            user.id if user else None,
        )
        await update.message.reply_text("❌ Bot owner/admin သာ ဤ command ကို သုံးနိုင်သည်။")
        return ConversationHandler.END
    if update.effective_chat.type != "private":
        await update.message.reply_text("❌ Bot PM ထဲတွင်သာ အသုံးပြုနိုင်သည်။")
        return ConversationHandler.END

    await _send_setmsg_menu(
        update.message,
        context.application.bot_data,
        user.id,
    )
    return SETMSG_SELECT


async def setmsg_page(update: Update, context: CallbackContext) -> int:
    query = update.callback_query
    await query.answer()
    user = update.effective_user
    if not user or not _is_owner_or_admin(user.id):
        await query.edit_message_text("❌ Bot owner/admin သာ ဤ command ကို သုံးနိုင်သည်။")
        return ConversationHandler.END

    match = re.fullmatch(r"setmsg_page_(\d+)", query.data or "")
    if not match:
        await query.edit_message_text("❌ Invalid page selection.")
        return ConversationHandler.END

    await _send_setmsg_menu(
        query,
        context.application.bot_data,
        user.id,
        int(match.group(1)),
        edit=True,
    )
    return SETMSG_SELECT


async def setmsg_select(update: Update, context: CallbackContext) -> int:
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "setmsg_cancel":
        await query.edit_message_text("❌ ဖျက်သိမ်းလိုက်ပါသည်။")
        return ConversationHandler.END

    key = data[len("setmsg_"):]
    if key not in CUSTOM_MSG_LABELS:
        await query.edit_message_text("❌ Invalid selection.")
        return ConversationHandler.END

    context.user_data["setmsg_key"] = key
    label = CUSTOM_MSG_LABELS[key]

    if key == "plus_reaction":
        current_reaction = _get_plus_reaction(context.application.bot_data)
        await query.edit_message_text(
            "⚙️ <b>Plus counter reaction</b>\n\n"
            f"လက်ရှိ reaction: {current_reaction['display']}\n\n"
            "အသုံးပြုလိုသော emoji တစ်ခုတည်းကို message အဖြစ် ပို့ပါ။\n"
            "Telegram Premium animated emoji ကို တိုက်ရိုက်ပို့လျှင် "
            "ID မရိုက်ဘဲ သိမ်းပေးမည်။\n\n"
            "<i>/reset — 👍 default ပြန်ထား</i>\n"
            "<i>/cancel — မပြောင်းဘဲ ထွက်မည်</i>",
            parse_mode="HTML",
        )
        return PLUS_REACTION_AWAIT

    if key == "number_words_link":
        current_link = context.application.bot_data.get(
            "number_words_link", "(မသတ်မှတ်ရသေးပါ)"
        )
        await query.edit_message_text(
            f"🔗 <b>{label}</b>\n\n"
            f"လက်ရှိ link: <code>{html_escape(str(current_link))}</code>\n\n"
            "အသုံးပြုလိုသော converter link သို့မဟုတ် Telegram username ကို ပို့ပါ။\n"
            "ဥပမာ: <code>https://t.me/number_to_words_bot</code>\n"
            "သို့မဟုတ် <code>@number_to_words_bot</code>\n\n"
            "<i>/reset — link ဖျက်ပြီး မသတ်မှတ်ထားသောအခြေအနေသို့ ပြန်ထား</i>\n"
            "<i>/cancel — မပြောင်းဘဲ ထွက်မည်</i>",
            parse_mode="HTML",
        )
        return SETMSG_AWAIT

    stored = _get_custom_msgs(context.application.bot_data).get(key, {})
    if key == "form":
        current, current_entities = _get_form_message_payload(
            context.application.bot_data
        )
    else:
        current = stored.get("text") or DEFAULT_MSGS.get(key, "(default)")
        current_entities = stored.get("entities")
    article_note = (
        "📄 လက်ရှိ message တွင် Telegram Article formatting ပါရှိသည်။\n"
        if stored.get("rich_message") else ""
    )
    setting_note = ""
    if key == "monthly_total_message":
        setting_note = (
            "🧩 အသုံးပြုနိုင်သော placeholders: {totals}, {empty}, {warning}\n"
            "📄 Telegram Article ဖြင့်လည်း custom layout ဖန်တီးနိုင်ပါသည်။\n\n"
        )
    elif key == "monthly_total_row":
        setting_note = "🧩 Placeholders: {khaifa}, {count}\n\n"
    elif key == "monthly_total_confirm_prompt":
        setting_note = (
            "🧩 Placeholders: {group_name}, {count}\n"
            "📄 Telegram Article ဖြင့်လည်း custom confirmation ဖန်တီးနိုင်ပါသည်။\n\n"
        )

    if key in {"confirm_button", "cancel_button"}:
        await query.edit_message_text(
            f"🔘 <b>{label}</b>\n\n"
            f"<b>လက်ရှိ button text:</b>\n"
            f"<blockquote>{html_escape(current[:800])}</blockquote>\n\n"
            "✏️ Button text အသစ်ကို တစ်ကြောင်းတည်း ပို့ပါ (1–64 characters)။\n\n"
            "<i>/reset — default ပြန်ထား</i>\n"
            "<i>/cancel — မပြောင်းဘဲ ထွက်မည်</i>",
            parse_mode="HTML",
        )
        return SETMSG_AWAIT

    if key == "digit_emoji":
        digit_map = _get_digit_map(context.application.bot_data)
        if digit_map:
            digits_preview = "".join(info["char"] for _, info in sorted(digit_map.items()))
            status = f"<b>လက်ရှိ (0→9):</b> <blockquote>{digits_preview}</blockquote>"
        else:
            status = "<b>လက်ရှိ:</b> မသတ်မှတ်ရသေး (plain digits သုံးနေသည်)"
        await query.edit_message_text(
            f"🔢 <b>{label}</b>\n\n"
            f"{status}\n\n"
            "✏️ <b>Animated number emoji 0 မှ 9 ထိ</b> — အစဉ်လိုက် တစ်ကြောင်းတည်း ပို့ပါ\n"
            "<i>ဥပမာ — Telegram emoji keyboard မှ</i> 0️⃣1️⃣2️⃣3️⃣4️⃣5️⃣6️⃣7️⃣8️⃣9️⃣\n\n"
            "<i>/reset — plain digits ပြန်ထား</i>\n"
            "<i>/cancel — ဖျက်သိမ်း</i>",
            parse_mode="HTML"
        )
        return SETMSG_AWAIT

    stored_entities = current_entities or []
    if stored_entities:
        preview = current[:800]
        prefix = (
            f"📝 {label}\n\n"
            "လက်ရှိ message:\n"
        )
        suffix = (
            "\n\n"
            f"{setting_note}"
            "✏️ အသစ်ရိုက်ထည့်ပါ (Premium animated emoji ပါ တိုက်ရိုက်ထည့်နိုင်သည်)\n"
            "📄 Telegram ရှိ Attach → Article မှ ပို့လျှင် formatting, headings, lists, tables, formulas နှင့် media များကို သိမ်းနိုင်သည်။\n\n"
            "/reset — default ပြန်ထား\n"
            "/cancel — ဖျက်သိမ်း"
        )
        preview_units = len(preview.encode("utf-16-le")) // 2
        prefix_units = len(prefix.encode("utf-16-le")) // 2
        preview_entities = _build_entities([
            {
                **entity,
                "offset": int(entity.get("offset", 0)) + prefix_units,
            }
            for entity in stored_entities
            if int(entity.get("offset", 0)) + int(entity.get("length", 0))
            <= preview_units
        ])
        if preview_entities:
            await query.edit_message_text(
                prefix + preview + suffix,
                entities=preview_entities,
            )
            return SETMSG_AWAIT

    await query.edit_message_text(
        f"📝 <b>{label}</b>\n\n"
        f"<b>လက်ရှိ message:</b>\n"
        f"<blockquote>{html_escape(current[:800])}</blockquote>\n\n"
        f"{article_note}"
        f"{setting_note}"
        "✏️ အသစ်ရိုက်ထည့်ပါ (Premium animated emoji ပါ တိုက်ရိုက်ထည့်နိုင်သည်)\n"
        "📄 Telegram ရှိ Attach → Article မှ ပို့လျှင် formatting, headings, lists, tables, formulas နှင့် media များကို သိမ်းနိုင်သည်။\n\n"
        "<i>/reset — default ပြန်ထား</i>\n"
        "<i>/cancel — ဖျက်သိမ်း</i>",
        parse_mode="HTML"
    )
    return SETMSG_AWAIT


async def setmsg_receive(update: Update, context: CallbackContext) -> int:
    msg = update.message
    text = msg.text or ""
    incoming_rich = _incoming_rich_message(msg)
    normalized_rich = None

    if text.strip() in ("/cancel", "cancel"):
        await msg.reply_text("❌ ဖျက်သိမ်းလိုက်ပါသည်။")
        return ConversationHandler.END

    key = context.user_data.get("setmsg_key")
    if not key:
        await msg.reply_text("❌ Session expired. /setmsg ထပ်စမ်းပါ။")
        return ConversationHandler.END

    if incoming_rich is not None:
        if key in _RICH_TEXT_ONLY_KEYS:
            await msg.reply_text(
                "❌ ဒီ setting က button label၊ emoji သို့မဟုတ် link field ဖြစ်သောကြောင့် "
                "Telegram Article မသုံးနိုင်ပါ။ Plain text သို့မဟုတ် emoji ကို ပို့ပါ။"
            )
            return SETMSG_AWAIT
        try:
            normalized_rich = _normalize_rich_message_for_input(incoming_rich)
        except (TypeError, ValueError) as exc:
            logging.warning("Rejected unsupported /setmsg Article: %s", exc)
            await msg.reply_text(
                "❌ Article content ကို မသိမ်းနိုင်ပါ။ Telegram Article ထဲတွင် "
                "text, heading, list, table, quotation, formula နှင့် supported media blocks များကို "
                "အသုံးပြုပြီး ပြန်ပို့ပါ။"
            )
            return SETMSG_AWAIT
        text = _rich_message_plain_text(normalized_rich) or "[Telegram Article content]"

    if not text.strip():
        await msg.reply_text(
            "❌ Plain text သို့မဟုတ် Telegram ရှိ Attach → Article မှပို့ထားသော Article ကို ပို့ပါ။"
        )
        return SETMSG_AWAIT

    if key in {
        "monthly_total_group_only",
        "monthly_total_db_error",
        "monthly_total_admin_only",
        "monthly_total_no_data",
        "monthly_total_expired",
    } and len(text) > 200:
        await msg.reply_text(
            "❌ Telegram callback alert စာသားသည် 200 characters ထက် မကျော်ရပါ။"
        )
        return SETMSG_AWAIT

    if key in {"confirm_button", "cancel_button"}:
        if (
            not text.strip()
            or len(text) > 64
            or "\n" in text
            or "\r" in text
        ):
            await msg.reply_text(
                "❌ Button text သည် တစ်ကြောင်းတည်းဖြစ်ရမည်၊ 1–64 characters အတွင်း ရှိရမည်။"
            )
            return SETMSG_AWAIT

    if key in _CUSTOM_KEYBOARD_BUTTON_KEYS and text.strip() != "/reset":
        if (
            not text.strip()
            or len(text) > 64
            or "\n" in text
            or "\r" in text
        ):
            error_key = (
                "schedule_button_invalid"
                if key in _SCHEDULE_ACTION_BUTTON_KEYS
                else "reply_button_invalid"
            )
            await _reply_custom(msg, context.application.bot_data, error_key)
            return SETMSG_AWAIT

        candidate = text
        candidate_entities = [
            entity.to_dict() for entity in (msg.entities or [])
        ]
        candidate_entity, candidate_emoji_id = _first_custom_emoji_entity(
            candidate_entities
        )
        if candidate_entity and candidate_emoji_id:
            candidate = _remove_entity_from_text(candidate, candidate_entity)
        candidate = _normalize_schedule_keyboard_text(candidate)

        other_keys = _CUSTOM_KEYBOARD_BUTTON_KEYS - {key}
        if any(
            candidate in _schedule_keyboard_labels(
                context.application.bot_data, other_key
            )
            for other_key in other_keys
        ):
            error_key = (
                "schedule_button_duplicate"
                if key in _SCHEDULE_ACTION_BUTTON_KEYS
                else "reply_button_duplicate"
            )
            await _reply_custom(msg, context.application.bot_data, error_key)
            return SETMSG_AWAIT

    if text.strip() == "/reset":
        custom = _get_custom_msgs(context.application.bot_data)
        if key in _CUSTOM_KEYBOARD_BUTTON_KEYS:
            _remember_schedule_button_alias(context.application.bot_data, key)
        if key == "number_words_link":
            context.application.bot_data.pop("number_words_link", None)
        else:
            custom.pop(key, None)
        if context.application.persistence:
            await context.application.persistence.flush()
        save_bot_config_to_mongo(context.application.bot_data)
        if key in {
            "schedule_set_command_description",
            "schedule_remove_command_description",
            "schedule_list_command_description",
        }:
            await _refresh_group_schedule_commands(
                context.bot, context.application.bot_data
            )
        label = CUSTOM_MSG_LABELS.get(key, key)
        await msg.reply_text(
            f"✅ <b>{label}</b> — default သို့ ပြန်သတ်မှတ်ပြီးပါပြီ။",
            parse_mode="HTML"
        )
        return ConversationHandler.END

    if key == "number_words_link":
        raw_link = text.strip()
        if re.fullmatch(r"@[A-Za-z0-9_]{5,32}", raw_link):
            link = f"https://t.me/{raw_link[1:]}"
        elif re.fullmatch(r"[A-Za-z0-9_]{5,32}", raw_link):
            link = f"https://t.me/{raw_link}"
        elif re.fullmatch(r"https?://\S+", raw_link):
            link = raw_link
        elif re.fullmatch(r"t\.me/\S+", raw_link):
            link = f"https://{raw_link}"
        else:
            await msg.reply_text(
                "❌ Link သို့မဟုတ် Telegram username ပုံစံမမှန်ပါ။\n"
                "ဥပမာ: https://t.me/number_to_words_bot သို့မဟုတ် "
                "@number_to_words_bot"
            )
            return SETMSG_AWAIT

        context.application.bot_data["number_words_link"] = link
        if context.application.persistence:
            await context.application.persistence.flush()
        save_bot_config_to_mongo(context.application.bot_data)
        await msg.reply_text(
            f"✅ <b>{CUSTOM_MSG_LABELS[key]}</b> — သိမ်းဆည်းပြီးပါပြီ။\n"
            f"<code>{html_escape(link)}</code>",
            parse_mode="HTML",
        )
        return ConversationHandler.END

    # Store text + entities (premium animated emoji entities preserved)
    entities_raw = None
    if msg.entities:
        try:
            entities_raw = [e.to_dict() for e in msg.entities]
        except Exception:
            entities_raw = None

    custom = _get_custom_msgs(context.application.bot_data)
    if key in _CUSTOM_KEYBOARD_BUTTON_KEYS:
        _remember_schedule_button_alias(context.application.bot_data, key)
    message_config = {"text": text, "entities": entities_raw}
    if normalized_rich is not None:
        message_config["rich_message"] = normalized_rich
        message_config["entities"] = None
    if key == "form":
        # /form now stores the complete user-provided message, including all
        # report fields after the intro.
        message_config["includes_template"] = True
    custom[key] = message_config
    if context.application.persistence:
        await context.application.persistence.flush()
    save_bot_config_to_mongo(context.application.bot_data)
    if key in {
        "schedule_set_command_description",
        "schedule_remove_command_description",
        "schedule_list_command_description",
    }:
        await _refresh_group_schedule_commands(
            context.bot, context.application.bot_data
        )

    label = CUSTOM_MSG_LABELS.get(key, key)
    if normalized_rich is not None:
        preview = html_escape(text[:350])
        article_preview = f"\n\n<blockquote>{preview}</blockquote>" if preview else ""
        await msg.reply_text(
            f"✅ <b>{html_escape(label)}</b> — Telegram Article formatting ပါဝင်သော "
            f"content ကို သိမ်းဆည်းပြီးပါပြီ။{article_preview}",
            parse_mode="HTML",
        )
        return ConversationHandler.END

    emoji_note = " ✨ (Premium emoji သိမ်းဆည်းပြီး)" if entities_raw else ""
    confirmation_prefix = f"✅ {label} — သိမ်းဆည်းပြီးပါပြီ!{emoji_note}\n\n"
    confirmation_text = confirmation_prefix + text[:500]
    confirmation_entities = None
    if entities_raw:
        prefix_units = len(confirmation_prefix.encode("utf-16-le")) // 2
        confirmation_entities = _build_entities([
            {
                **entity,
                "offset": int(entity.get("offset", 0)) + prefix_units,
            }
            for entity in entities_raw
            if int(entity.get("offset", 0)) + int(entity.get("length", 0))
            <= len(text[:500].encode("utf-16-le")) // 2
        ])
    if confirmation_entities:
        await msg.reply_text(
            confirmation_text,
            entities=confirmation_entities,
        )
    else:
        await msg.reply_text(
            f"✅ <b>{label}</b> — သိမ်းဆည်းပြီးပါပြီ!{emoji_note}\n\n"
            f"<blockquote>{text[:500]}</blockquote>",
            parse_mode="HTML",
        )
    return ConversationHandler.END


async def setmsg_cancel_conv(update: Update, context: CallbackContext) -> int:
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text("❌ ဖျက်သိမ်းလိုက်ပါသည်။")
    elif update.message:
        await update.message.reply_text("❌ ဖျက်သိမ်းလိုက်ပါသည်။")
    return ConversationHandler.END


def _safe_substitute(raw_text: str, **fmt) -> str:
    """Replace only known {key} placeholders using regex — never raises.

    Unknown or malformed {…} patterns are left intact, so animated emoji
    and other literal braces in the text are preserved safely.
    """
    if not fmt or "{" not in raw_text:
        return raw_text

    def _replacer(m: re.Match) -> str:
        key = m.group(1)
        return str(fmt[key]) if key in fmt else m.group(0)

    return re.sub(r'\{(\w+)\}', _replacer, raw_text)


def _apply_fmt_and_adjust_entities(raw_text: str, entities_raw, **fmt) -> tuple:
    """Apply safe placeholder substitution to raw_text and shift entity offsets.

    Returns (rendered_text, adjusted_entities_raw_list | None).
    Uses _safe_substitute() instead of str.format() so unknown/malformed
    {…} patterns (e.g. from animated emoji surroundings) never cause failures.
    """
    if not fmt or "{" not in raw_text:
        return raw_text, (list(entities_raw) if entities_raw else None)

    rendered = _safe_substitute(raw_text, **fmt)

    if not entities_raw:
        return rendered, None

    if rendered == raw_text:
        # Nothing was replaced — offsets unchanged
        return rendered, list(entities_raw)

    # Entity offsets and lengths are UTF-16 code units. Replay substitutions
    # left-to-right and remap both ends of every entity across each replacement.
    adjusted = [dict(e) for e in entities_raw]
    working = raw_text

    for key, val in fmt.items():
        placeholder = "{" + key + "}"
        val_str = str(val)
        placeholder_length = _utf16_len(placeholder)
        replacement_length = _utf16_len(val_str)
        delta = replacement_length - placeholder_length
        search_from = 0
        while True:
            idx = working.find(placeholder, search_from)
            if idx == -1:
                break

            start_ph = _utf16_len(working[:idx])
            end_ph = start_ph + placeholder_length
            if delta != 0:
                for entity in adjusted:
                    try:
                        entity_start = int(entity.get("offset", 0))
                        entity_length = int(entity.get("length", 0))
                    except (TypeError, ValueError):
                        entity["length"] = 0
                        continue
                    entity_end = entity_start + entity_length

                    if entity_end <= start_ph:
                        # Entity is wholly before the placeholder.
                        continue
                    if entity_start >= end_ph:
                        # Entity is wholly after the placeholder.
                        entity["offset"] = entity_start + delta
                    elif entity_start <= start_ph and entity_end >= end_ph:
                        # Entity encloses the placeholder (common for bold/italic).
                        entity["length"] = entity_length + delta
                    elif entity_start < start_ph < entity_end <= end_ph:
                        # Entity overlaps only the placeholder's left edge.
                        entity["length"] = start_ph - entity_start
                    elif start_ph <= entity_start < end_ph < entity_end:
                        # Entity overlaps only the placeholder's right edge.
                        entity["offset"] = start_ph + replacement_length
                        entity["length"] = entity_end - end_ph
                    else:
                        # An entity contained inside the replaced placeholder cannot
                        # safely retain its original coordinates (notably custom emoji).
                        entity["length"] = 0

            working = working[:idx] + val_str + working[idx + len(placeholder):]
            search_from = idx + len(val_str)

    return rendered, adjusted or None


def _adjust_entities_for_count(template: str, entities_raw, count: int) -> tuple:
    """Convenience wrapper around _apply_fmt_and_adjust_entities for {count}."""
    return _apply_fmt_and_adjust_entities(template, entities_raw, count=count)


def _utf16_len(s: str) -> int:
    """UTF-16 code-unit length — the unit Telegram uses for entity offsets."""
    return len(s.encode("utf-16-le")) // 2


def _filter_valid_entities(text: str, entities_raw, *, message_key: str) -> list | None:
    """Drop stale entity ranges instead of letting Telegram reject the whole reply."""
    if not entities_raw:
        return None

    text_length = _utf16_len(text)
    valid = []
    for raw in entities_raw:
        try:
            entity = dict(raw)
            offset = int(entity.get("offset", 0))
            length = int(entity.get("length", 0))
        except (TypeError, ValueError):
            logging.warning("Ignoring malformed entity for custom message %s.", message_key)
            continue

        entity_type = entity.get("type")
        custom_emoji_id = entity.get("custom_emoji_id") or entity.get("customEmojiId")
        if (
            offset < 0
            or length <= 0
            or offset + length > text_length
            or (entity_type == "custom_emoji" and not custom_emoji_id)
        ):
            logging.warning(
                "Ignoring invalid entity for custom message %s: type=%s offset=%s length=%s text_length=%s",
                message_key, entity_type, offset, length, text_length,
            )
            continue
        valid.append(entity)

    return valid or None


def _get_digit_map(bot_data: dict) -> dict:
    """Parse stored digit_emoji data into {digit_str: {"char": ..., "cid": ...}}.

    Expects the owner to have sent animated emoji in order 0–9 (10 emojis).
    Entity order in the message = digit order.
    """
    stored = _get_custom_msgs(bot_data).get("digit_emoji", {})
    if not stored:
        return {}
    text = stored.get("text", "")
    raw_ents = stored.get("entities") or []
    if not text or not raw_ents:
        return {}

    digit_ents = sorted(
        [e for e in raw_ents if e.get("type") == "custom_emoji"],
        key=lambda e: e.get("offset", 0),
    )
    if not digit_ents:
        return {}

    utf16_bytes = text.encode("utf-16-le")
    digit_map: dict = {}
    for i, ent in enumerate(digit_ents[:10]):
        off   = ent.get("offset", 0) * 2
        length = ent.get("length", 1) * 2
        try:
            char = utf16_bytes[off: off + length].decode("utf-16-le")
        except Exception:
            continue
        cid = ent.get("custom_emoji_id") or ent.get("customEmojiId")
        digit_map[str(i)] = {"char": char, "cid": cid}
    return digit_map


def _render_count(count: int, digit_map: dict) -> tuple:
    """Convert an integer count to (text, entities_raw).

    Uses animated emoji for each digit when digit_map is set.
    Returned entity offsets are relative to the start of the returned text.
    """
    text = ""
    entities_raw: list = []
    for d in str(count):
        info = digit_map.get(d)
        if info and info.get("cid"):
            off  = _utf16_len(text)
            char = info["char"]
            entities_raw.append({
                "type": "custom_emoji",
                "offset": off,
                "length": _utf16_len(char),
                "custom_emoji_id": info["cid"],
            })
            text += char
        else:
            text += d
    return text, entities_raw


async def _reply_custom_plus(message, bot_data: dict, count: int) -> None:
    """Send the plus-count reply with animated digits + template entity support."""
    stored   = _get_custom_msgs(bot_data).get("plus_fmt", {})
    template = stored.get("text") or DEFAULT_MSGS["plus_fmt"]
    tmpl_ents_raw: list = stored.get("entities") or []

    digit_map              = _get_digit_map(bot_data)
    count_text, count_ents = _render_count(count, digit_map)

    placeholder = "{count}"
    ph_str_idx  = template.find(placeholder)

    if ph_str_idx == -1:
        # No {count} in template — send as-is (no digit substitution)
        entities = _build_entities(tmpl_ents_raw) if tmpl_ents_raw else None
        if entities:
            await message.reply_text(template, entities=entities)
        else:
            await message.reply_text(template)
        return

    prefix = template[:ph_str_idx]
    suffix = template[ph_str_idx + len(placeholder):]
    text   = prefix + count_text + suffix

    # UTF-16 positions
    prefix_u16    = _utf16_len(prefix)
    ph_u16        = _utf16_len(placeholder)        # len("{count}") in UTF-16 units
    count_u16     = _utf16_len(count_text)
    delta         = count_u16 - ph_u16
    suffix_u16_at = prefix_u16 + ph_u16            # where suffix began (before shift)

    merged: list = []

    # Template entities: shift those that start at/after the suffix boundary
    for e in tmpl_ents_raw:
        e2 = dict(e)
        if e2.get("offset", 0) >= suffix_u16_at:
            e2["offset"] = e2["offset"] + delta
        merged.append(e2)

    # Count digit entities: shift right by prefix UTF-16 length
    for ce in count_ents:
        ce2 = dict(ce)
        ce2["offset"] = ce2.get("offset", 0) + prefix_u16
        merged.append(ce2)

    # Sort by offset
    merged.sort(key=lambda e: e.get("offset", 0))

    entities = _build_entities(merged) if merged else None
    if entities:
        await message.reply_text(text, entities=entities)
    else:
        await message.reply_text(text)


# ─── Animated-count helpers ──────────────────────────────────────────────────

def _insert_animated_count(
    template: str,
    count_val: int,
    count_key: str,
    digit_map: dict,
    entities_raw=None,
) -> tuple:
    """Replace a count placeholder while preserving template custom-emoji entities."""
    count_text, count_ents_raw = _render_count(count_val, digit_map)
    placeholder = "{" + count_key + "}"
    ph_idx = template.find(placeholder)
    template_entities = [dict(e) for e in (entities_raw or [])]
    if ph_idx == -1:
        return template, template_entities

    prefix = template[:ph_idx]
    suffix = template[ph_idx + len(placeholder):]
    final = prefix + count_text + suffix
    prefix_u16 = _utf16_len(prefix)
    placeholder_u16 = _utf16_len(placeholder)
    count_u16 = _utf16_len(count_text)
    delta = count_u16 - placeholder_u16
    suffix_boundary = prefix_u16 + placeholder_u16

    shifted_template_entities = []
    for entity in template_entities:
        entity = dict(entity)
        if entity.get("offset", 0) >= suffix_boundary:
            entity["offset"] = entity["offset"] + delta
        shifted_template_entities.append(entity)

    shifted_count_entities = [
        {**dict(entity), "offset": entity.get("offset", 0) + prefix_u16}
        for entity in count_ents_raw
    ]
    merged = shifted_template_entities + shifted_count_entities
    merged.sort(key=lambda entity: entity.get("offset", 0))
    return final, merged


async def _reply_custom_animated(message, bot_data: dict, key: str,
                                  animated_counts: dict = None,
                                  reply_markup=None, **other_fmt):
    """Reply with a customisable message, substituting {key} placeholders with
    animated digits for each entry in animated_counts={placeholder: int_value}.

    Non-count placeholders in other_fmt are substituted first with entity-offset
    adjustment; then each animated count placeholder is replaced using _render_count.
    """
    stored     = _get_custom_msgs(bot_data).get(key, {})
    raw_text   = stored.get("text") or DEFAULT_MSGS.get(key, "")
    raw_ents   = stored.get("entities") or []
    digit_map  = _get_digit_map(bot_data)

    # Step 1: substitute non-count placeholders (adjusts entity offsets)
    text, working_ents = _apply_fmt_and_adjust_entities(raw_text, raw_ents, **other_fmt)
    working_ents = list(working_ents or [])

    # Step 2: substitute each animated-count placeholder
    for count_key, count_val in (animated_counts or {}).items():
        placeholder = "{" + count_key + "}"
        ph_idx = text.find(placeholder)
        if ph_idx == -1:
            continue
        count_text, count_ents_raw = _render_count(count_val, digit_map)
        prefix     = text[:ph_idx]
        suffix     = text[ph_idx + len(placeholder):]
        prefix_u16 = _utf16_len(prefix)
        ph_u16     = _utf16_len(placeholder)
        count_u16  = _utf16_len(count_text)
        delta      = count_u16 - ph_u16
        sfx_start  = prefix_u16 + ph_u16

        new_ents = []
        for e in working_ents:
            e2 = dict(e)
            if e2.get("offset", 0) >= sfx_start:
                e2["offset"] = e2["offset"] + delta
            new_ents.append(e2)
        for ce in count_ents_raw:
            new_ents.append({**ce, "offset": ce.get("offset", 0) + prefix_u16})
        new_ents.sort(key=lambda e: e.get("offset", 0))
        working_ents = new_ents
        text = prefix + count_text + suffix

    entities = _build_entities(working_ents) if working_ents else None
    if entities:
        await message.reply_text(text, entities=entities, reply_markup=reply_markup)
    else:
        await message.reply_text(text, reply_markup=reply_markup)


async def _send_total_plus(message, bot_data: dict,
                            entries: dict, grand_total: int, names: dict) -> None:
    """Build and send the complete total-plus counter as a single message.

    Header, row format, and total line are all customisable; counts inside
    rows and the grand total use animated digits when digit_map is set.
    """
    digit_map = _get_digit_map(bot_data)

    hdr_stored   = _get_custom_msgs(bot_data).get("total_plus_header", {})
    hdr_text     = hdr_stored.get("text") or DEFAULT_MSGS["total_plus_header"]
    hdr_ents_raw = list(hdr_stored.get("entities") or [])
    row_stored   = _get_custom_msgs(bot_data).get("total_plus_row", {})
    grand_stored = _get_custom_msgs(bot_data).get("total_plus_grand", {})
    row_tmpl     = row_stored.get("text") or DEFAULT_MSGS["total_plus_row"]
    row_ents_raw = row_stored.get("entities") or []
    grand_tmpl   = grand_stored.get("text") or DEFAULT_MSGS["total_plus_grand"]
    grand_ents_raw = grand_stored.get("entities") or []

    text: str    = ""
    all_ents: list = []

    def _push(chunk: str, chunk_ents=None):
        nonlocal text
        base = _utf16_len(text)
        if chunk_ents:
            for e in chunk_ents:
                all_ents.append({**dict(e), "offset": e.get("offset", 0) + base})
        text += chunk

    def _push_count(
        tmpl: str,
        count_key: str,
        count_val: int,
        template_entities=None,
        **pre_fmt,
    ):
        """Substitute fields and animated counts without dropping template emoji entities."""
        pre, pre_entities = _apply_fmt_and_adjust_entities(
            tmpl, template_entities, **pre_fmt
        )
        chunk, chunk_ents = _insert_animated_count(
            pre,
            count_val,
            count_key,
            digit_map,
            entities_raw=pre_entities,
        )
        _push(chunk, chunk_ents)

    # --- Header ---
    _push(hdr_text, hdr_ents_raw)
    _push("\n\n")

    # --- Rows ---
    items = list(entries.items())
    for j, (uid, cnt) in enumerate(items, 1):
        name = names.get(uid, str(uid))
        _push_count(
            row_tmpl, "count", cnt, template_entities=row_ents_raw, i=j, name=name
        )
        if j < len(items):
            _push("\n")

    # --- Grand total ---
    _push("\n\n")
    _push_count(
        grand_tmpl,
        "grand_total",
        grand_total,
        template_entities=grand_ents_raw,
    )

    entities = _build_entities(all_ents) if all_ents else None
    if entities:
        await message.reply_text(text, entities=entities)
    else:
        await message.reply_text(text)


# ============================================================
# MONGODB CONNECTION
# ============================================================
_mongo_client = None
_mongo_db = None

def get_mongo_db():
    global _mongo_client, _mongo_db
    if _mongo_db is not None:
        return _mongo_db
    uri = os.getenv("MONGO_URI")
    if not uri:
        logging.warning("MONGO_URI not set — MongoDB disabled")
        return None
    try:
        _mongo_client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        _mongo_client.admin.command("ping")
        _mongo_db = _mongo_client["deposit_bot"]
        logging.info("MongoDB connected OK")
    except Exception as e:
        logging.warning(f"MongoDB connection failed: {e}")
        _mongo_db = None
    return _mongo_db


# ============================================================
# PLUS COUNTER DATA  (MongoDB-backed, JSON fallback)
# ============================================================
PLUS_DATA_FILE = os.path.join(os.path.dirname(__file__), 'plus_data.json')

plus_counters: dict = {}
plus_names: dict = {}
plus_counted_msgs: dict = {}

# Green alert daily counter — (chat_id, date_key) -> count  (in-memory only, resets each day)
GREEN_ALERT_THRESHOLD = 10  # start alerting from the (THRESHOLD+1)-th submission
green_counters: dict = {}


def _plus_key_to_str(key: tuple) -> str:
    return f"{key[0]}:{key[1]}"


def _str_to_plus_key(s: str) -> tuple:
    parts = s.split(":", 1)
    return (int(parts[0]), int(parts[1]))


def save_plus_data() -> None:
    data = {
        "counters":     {_plus_key_to_str(k): v for k, v in plus_counters.items()},
        "names":        {str(k): v for k, v in plus_names.items()},
        "counted_msgs": {_plus_key_to_str(k): v for k, v in plus_counted_msgs.items()},
    }
    # MongoDB save
    db = get_mongo_db()
    if db is not None:
        try:
            db["plus_data"].replace_one({"_id": "plus_data"}, {"_id": "plus_data", **data}, upsert=True)
        except PyMongoError as e:
            logging.warning(f"MongoDB save_plus_data error: {e}")
    # JSON fallback
    try:
        with open(PLUS_DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception as e:
        logging.warning(f"JSON save_plus_data error: {e}")


def load_plus_data() -> None:
    global plus_counters, plus_names, plus_counted_msgs
    data = None
    # Try MongoDB first
    db = get_mongo_db()
    if db is not None:
        try:
            doc = db["plus_data"].find_one({"_id": "plus_data"})
            if doc:
                data = doc
                logging.info("plus_data loaded from MongoDB")
        except PyMongoError as e:
            logging.warning(f"MongoDB load_plus_data error: {e}")
    # Fallback to JSON
    if data is None:
        try:
            with open(PLUS_DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            logging.info("plus_data loaded from JSON fallback")
        except FileNotFoundError:
            data = {}
        except Exception as e:
            logging.warning(f"JSON load_plus_data error: {e}")
            data = {}
    plus_counters     = {_str_to_plus_key(k): v for k, v in data.get("counters", {}).items()}
    plus_names        = {int(k): v for k, v in data.get("names", {}).items()}
    raw_msgs = data.get("counted_msgs", {})
    plus_counted_msgs = {} if isinstance(raw_msgs, list) else {_str_to_plus_key(k): v for k, v in raw_msgs.items()}
    logging.info(f"plus_data ready: {len(plus_counters)} counters, {len(plus_counted_msgs)} msgs")


load_plus_data()


# ============================================================
# DATA MSG MAP  (MongoDB-backed, JSON fallback)
# ============================================================
DATA_MSG_MAP_FILE = os.path.join(os.path.dirname(__file__), 'data_msg_map.json')
data_msg_map: dict = {}


def _data_key_to_str(key: tuple) -> str:
    return f"{key[0]}:{key[1]}"


def _str_to_data_key(s: str) -> tuple:
    parts = s.split(":", 1)
    return (int(parts[0]), int(parts[1]))


# ============================================================
# BOT CONFIG  (custom_msgs + start_buttons → MongoDB)
# ============================================================

def save_bot_config_to_mongo(bot_data: dict) -> None:
    """Persist custom_msgs and start_buttons to MongoDB bot_config collection."""
    db = get_mongo_db()
    if db is None:
        return
    try:
        payload = {
            "_id":          "bot_config",
            "custom_msgs":  bot_data.get("custom_msgs", {}),
            "schedule_button_aliases": bot_data.get("schedule_button_aliases", {}),
            "start_buttons": bot_data.get("start_buttons", []),
            "plus_reaction": _get_plus_reaction(bot_data),
            "number_words_link": bot_data.get("number_words_link"),
        }
        db["bot_config"].replace_one({"_id": "bot_config"}, payload, upsert=True)
        logging.info("bot_config saved to MongoDB")
    except PyMongoError as e:
        logging.warning(f"MongoDB save_bot_config error: {e}")


def load_bot_config_from_mongo(bot_data: dict) -> None:
    """Restore custom_msgs and start_buttons from MongoDB into bot_data (in-place)."""
    db = get_mongo_db()
    if db is None:
        return
    try:
        doc = db["bot_config"].find_one({"_id": "bot_config"})
        if doc:
            if "custom_msgs" in doc:
                bot_data["custom_msgs"] = doc["custom_msgs"]
                logging.info(f"bot_config: restored {len(doc['custom_msgs'])} custom_msgs from MongoDB")
            if "schedule_button_aliases" in doc:
                bot_data["schedule_button_aliases"] = doc["schedule_button_aliases"]
            if "start_buttons" in doc:
                bot_data["start_buttons"] = doc["start_buttons"]
                logging.info(f"bot_config: restored {len(doc['start_buttons'])} start_buttons from MongoDB")
            if "plus_reaction" in doc:
                bot_data["plus_reaction"] = doc["plus_reaction"]
                logging.info("bot_config: restored plus reaction from MongoDB")
            if doc.get("number_words_link"):
                bot_data["number_words_link"] = doc["number_words_link"]
                logging.info("bot_config: restored number converter link from MongoDB")
        else:
            logging.info("bot_config: no saved config in MongoDB (first run)")
    except PyMongoError as e:
        logging.warning(f"MongoDB load_bot_config error: {e}")


def save_data_msg_map() -> None:
    serializable = {_data_key_to_str(k): v for k, v in data_msg_map.items()}
    # MongoDB save
    db = get_mongo_db()
    if db is not None:
        try:
            db["data_msg_map"].replace_one(
                {"_id": "data_msg_map"},
                {"_id": "data_msg_map", "entries": serializable},
                upsert=True
            )
        except PyMongoError as e:
            logging.warning(f"MongoDB save_data_msg_map error: {e}")
    # JSON fallback
    try:
        with open(DATA_MSG_MAP_FILE, "w", encoding="utf-8") as f:
            json.dump(serializable, f, ensure_ascii=False)
    except Exception as e:
        logging.warning(f"JSON save_data_msg_map error: {e}")


def load_data_msg_map() -> None:
    global data_msg_map
    raw = None
    # Try MongoDB first
    db = get_mongo_db()
    if db is not None:
        try:
            doc = db["data_msg_map"].find_one({"_id": "data_msg_map"})
            if doc:
                raw = doc.get("entries", {})
                logging.info("data_msg_map loaded from MongoDB")
        except PyMongoError as e:
            logging.warning(f"MongoDB load_data_msg_map error: {e}")
    # Fallback to JSON
    if raw is None:
        try:
            with open(DATA_MSG_MAP_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            logging.info("data_msg_map loaded from JSON fallback")
        except FileNotFoundError:
            raw = {}
        except Exception as e:
            logging.warning(f"JSON load_data_msg_map error: {e}")
            raw = {}
    data_msg_map = {_str_to_data_key(k): v for k, v in raw.items()}
    logging.info(f"data_msg_map ready: {len(data_msg_map)} entries")


load_data_msg_map()


# ============================================================
# GROUP DATA HELPERS  (MongoDB-backed, pickle fallback via bot_data)
# ============================================================
def mg_save_group_data(chat_id: str, date_key: str, entries: list) -> None:
    """Save a single chat+date entries list to MongoDB."""
    db = get_mongo_db()
    if db is None:
        return
    try:
        db["group_data"].replace_one(
            {"_id": f"{chat_id}:{date_key}"},
            {"_id": f"{chat_id}:{date_key}", "chat_id": chat_id, "date_key": date_key, "entries": entries},
            upsert=True
        )
    except PyMongoError as e:
        logging.warning(f"MongoDB mg_save_group_data error: {e}")


def mg_load_group_data(chat_id: str, date_key: str) -> list:
    """Load entries for a single chat+date from MongoDB."""
    db = get_mongo_db()
    if db is None:
        return []
    try:
        doc = db["group_data"].find_one({"_id": f"{chat_id}:{date_key}"})
        return doc["entries"] if doc else []
    except PyMongoError as e:
        logging.warning(f"MongoDB mg_load_group_data error: {e}")
        return []


def mg_delete_group_data(chat_id: str, date_key: str) -> None:
    """Delete a chat+date from MongoDB."""
    db = get_mongo_db()
    if db is None:
        return
    try:
        db["group_data"].delete_one({"_id": f"{chat_id}:{date_key}"})
    except PyMongoError as e:
        logging.warning(f"MongoDB mg_delete_group_data error: {e}")


def mg_delete_all_group_data(chat_id: str) -> None:
    """Delete all dates for a chat from MongoDB."""
    db = get_mongo_db()
    if db is None:
        return
    try:
        db["group_data"].delete_many({"chat_id": chat_id})
    except PyMongoError as e:
        logging.warning(f"MongoDB mg_delete_all_group_data error: {e}")


# Phone / ID extracts are stored separately from Showdata so the original
# Showdata formatting and its existing records remain unchanged.
def mg_save_phone_id_report_entries(chat_id: str, date_key: str, entries: list) -> None:
    db = get_mongo_db()
    if db is None:
        return
    try:
        db["phone_id_reports"].replace_one(
            {"_id": f"{chat_id}:{date_key}"},
            {
                "_id": f"{chat_id}:{date_key}",
                "chat_id": chat_id,
                "date_key": date_key,
                "entries": entries,
            },
            upsert=True,
        )
    except PyMongoError as e:
        logging.warning("MongoDB phone_id_reports save error: %s", e)


def mg_load_phone_id_report_entries(chat_id: str, date_key: str) -> list:
    db = get_mongo_db()
    if db is None:
        return []
    try:
        doc = db["phone_id_reports"].find_one({"_id": f"{chat_id}:{date_key}"})
        return doc.get("entries", []) if doc else []
    except PyMongoError as e:
        logging.warning("MongoDB phone_id_reports load error: %s", e)
        return []


def mg_delete_phone_id_report_entries(chat_id: str, date_key: str) -> None:
    db = get_mongo_db()
    if db is None:
        return
    try:
        db["phone_id_reports"].delete_one({"_id": f"{chat_id}:{date_key}"})
    except PyMongoError as e:
        logging.warning("MongoDB phone_id_reports delete error: %s", e)


def mg_delete_all_phone_id_report_entries(chat_id: str) -> None:
    db = get_mongo_db()
    if db is None:
        return
    try:
        db["phone_id_reports"].delete_many({"chat_id": chat_id})
    except PyMongoError as e:
        logging.warning("MongoDB phone_id_reports delete-all error: %s", e)


def _get_phone_id_report_entries(bot_data: dict, chat_id: str, date_key: str) -> list:
    """Read MongoDB first and use PicklePersistence as the fallback."""
    entries = mg_load_phone_id_report_entries(chat_id, date_key)
    if entries:
        return [dict(entry) for entry in entries]
    cached = (
        bot_data.get("phone_id_reports", {})
        .get(str(chat_id), {})
        .get(str(date_key), [])
    )
    return [dict(entry) for entry in cached]


def _save_phone_id_report_entries(
    bot_data: dict, chat_id: str, date_key: str, entries: list
) -> None:
    chat_id = str(chat_id)
    date_key = str(date_key)
    stored = [dict(entry) for entry in entries]
    bot_data.setdefault("phone_id_reports", {}).setdefault(chat_id, {})[date_key] = stored
    mg_save_phone_id_report_entries(chat_id, date_key, stored)


def _delete_phone_id_report_entries(
    bot_data: dict, chat_id: str, date_key: str
) -> None:
    chat_id = str(chat_id)
    date_key = str(date_key)
    mg_delete_phone_id_report_entries(chat_id, date_key)
    by_chat = bot_data.get("phone_id_reports", {}).get(chat_id, {})
    by_chat.pop(date_key, None)
    if not by_chat:
        bot_data.get("phone_id_reports", {}).pop(chat_id, None)


def _delete_phone_id_reports_for_date(
    bot_data: dict, date_key: str, db=None
) -> int:
    """Clear one reporting day for every group from MongoDB and PicklePersistence."""
    removed = 0
    db = db if db is not None else get_mongo_db()
    if db is not None:
        try:
            result = db["phone_id_reports"].delete_many({"date_key": str(date_key)})
            removed = result.deleted_count
        except Exception as e:
            logging.warning("MongoDB phone_id_reports daily clear error: %s", e)
    for chat_id, days in list(bot_data.get("phone_id_reports", {}).items()):
        if str(date_key) in days:
            del days[str(date_key)]
            if not days:
                bot_data["phone_id_reports"].pop(chat_id, None)
    return removed


def _delete_all_phone_id_reports_for_chat(bot_data: dict, chat_id: str) -> None:
    chat_id = str(chat_id)
    mg_delete_all_phone_id_report_entries(chat_id)
    bot_data.get("phone_id_reports", {}).pop(chat_id, None)


def get_all_duplicate_ids() -> list:
    """Return list of duplicate entry IDs from MongoDB group_data.
    Each item: {'id': str, 'poster_count': int, 'posters': list[str]}
    """
    db = get_mongo_db()
    if db is None:
        return []
    try:
        seen = {}
        for doc in db["group_data"].find({}, {"entries": 1, "chat_id": 1}):
            chat_id = str(doc.get("chat_id", "unknown"))
            for entry in doc.get("entries", []):
                if not isinstance(entry, str):
                    continue
                if entry not in seen:
                    seen[entry] = []
                if chat_id not in seen[entry]:
                    seen[entry].append(chat_id)
        dupes = []
        for entry, chat_ids in seen.items():
            if len(chat_ids) > 1:
                dupes.append({
                    "id": entry,
                    "poster_count": len(chat_ids),
                    "posters": chat_ids,
                })
        return dupes
    except PyMongoError as e:
        logging.warning(f"MongoDB get_all_duplicate_ids error: {e}")
        return []


# ============================================================
# REPORT TEMPLATE
# ============================================================
REPORT_TEMPLATE = (
    "Gmail        - \n"
    "  \n"
    "Tele name    - \n"
    "    \n"
    "Username    - \n"
    "    \n"
    "Date        - \n"
    "    \n"
    "Age         - \n"
    "    \n"
    "Current work - \n"
    "    \n"
    "Phone number      - \n"
    "\n"
    "\n"
    "Khaifa - "
)


DAILY_AUTO_CLEAR_HOUR = 7


def get_yangon_tz() -> pytz.timezone:
    return pytz.timezone('Asia/Yangon')


def get_data_key() -> str:
    try:
        tz = get_yangon_tz()
        now = datetime.now(tz)
    except Exception:
        now = datetime.now()

    cut_off_time = time(hour=DAILY_AUTO_CLEAR_HOUR, minute=0, second=0)

    if now.time() < cut_off_time:
        work_day = now.date() - timedelta(days=1)
    else:
        work_day = now.date()

    return work_day.strftime('%Y-%m-%d')


get_today_key = get_data_key


async def save_chat_id(chat_id: int, context: CallbackContext, chat_type: str) -> None:
    if 'users' not in context.application.bot_data:
        context.application.bot_data['users'] = set()
    if 'groups' not in context.application.bot_data:
        context.application.bot_data['groups'] = set()

    if chat_type == 'private' and chat_id not in context.application.bot_data['users']:
        context.application.bot_data['users'].add(chat_id)
    elif chat_type in ['group', 'supergroup'] and chat_id not in context.application.bot_data['groups']:
        context.application.bot_data['groups'].add(chat_id)

    if context.application.persistence:
        await context.application.persistence.flush()


# ============================================================
# ADMIN ERROR NOTIFICATION
# ============================================================

async def notify_admins_error(context: CallbackContext, error_text: str) -> None:
    msg = (
        f"⚠️ <b>Bot Error Alert</b>\n\n"
        f"<pre>{error_text[:3000]}</pre>"
    )
    for admin_id in ADMIN_IDS:
        try:
            await context.application.bot.send_message(
                chat_id=admin_id,
                text=msg,
                parse_mode='HTML'
            )
        except Exception as e:
            logging.warning(f"notify_admins_error: could not reach {admin_id}: {e}")


# ============================================================
# MATH CALCULATOR (PM only)
# ============================================================

def _safe_eval_math(expr: str):
    expr = expr.strip()
    expr = expr.replace('×', '*').replace('÷', '/').replace('^', '**')
    expr = expr.replace(',', '')

    allowed_names = {k: getattr(math, k) for k in dir(math) if not k.startswith('_')}
    allowed_names.update({'abs': abs, 'round': round, 'int': int, 'float': float})

    try:
        code = compile(expr, '<string>', 'eval')
        result = eval(code, {"__builtins__": {}}, allowed_names)
        return result
    except ZeroDivisionError:
        raise ValueError("Division by zero")
    except Exception:
        raise ValueError("Invalid expression")


def _looks_like_math(text: str) -> bool:
    text = text.strip()
    if re.match(r'^[\d\s\+\-\*\/\(\)\.\,\%\^×÷]+$', text):
        if re.search(r'\d', text) and re.search(r'[\+\-\*\/\^×÷]', text):
            return True
    if re.match(r'^[\d\s\(\)]+[\+\-\*\/\^×÷][\d\s\(\)\.]+', text):
        return True
    return False


async def handle_pm_math(update: Update, context: CallbackContext) -> None:
    msg = update.message
    if not msg or not msg.text:
        return
    if update.effective_chat.type != 'private':
        return

    text = msg.text.strip()
    if text.startswith('/'):
        return
    if not _looks_like_math(text):
        return

    try:
        result = _safe_eval_math(text)
        if isinstance(result, float):
            result_str = str(int(result)) if result == int(result) else f"{result:.10g}"
        else:
            result_str = str(result)

        await msg.reply_text(
            f"<b>{text} = {result_str}</b>",
            parse_mode='HTML'
        )
    except ValueError:
        pass
    except Exception:
        pass


# ============================================================
# COMMANDS
# ============================================================

async def start(update: Update, context: CallbackContext) -> None:
    await main_menu_command(update, context, show_welcome=True)


async def help_command(update: Update, context: CallbackContext) -> None:
    await save_chat_id(update.effective_chat.id, context, update.effective_chat.type)
    await _reply_custom(update.message, context.application.bot_data, "help")


def _update_message(update: Update):
    """Return the best replyable message for any Telegram update type."""
    effective_message = getattr(update, "effective_message", None)
    if effective_message is not None:
        return effective_message
    if update.message is not None:
        return update.message
    return update.callback_query.message if update.callback_query else None


async def report_form_command(update: Update, context: CallbackContext) -> None:
    await save_chat_id(update.effective_chat.id, context, update.effective_chat.type)
    stored = _get_custom_msgs(context.application.bot_data).get("form", {})
    await _reply_custom(
        update.message,
        context.application.bot_data,
        "form",
        suffix="" if stored.get("includes_template") else REPORT_TEMPLATE,
    )


MAIN_REPLY_KEYBOARD_VERSION = "group-schedule-monthly-admin-v6"


def _main_reply_keyboard(
    bot_data: dict,
    include_schedule: bool = False,
    include_admin_pm_controls: bool = False,
) -> ReplyKeyboardMarkup:
    """Build group/user controls and show global admin actions only in Admin PM."""
    rows = [
        [
            _schedule_keyboard_button(bot_data, "showdata_button", style="primary"),
            _schedule_keyboard_button(bot_data, "total_plus_button", style="primary"),
        ],
        [
            _schedule_keyboard_button(bot_data, "clear_data_button", style="danger"),
            _schedule_keyboard_button(bot_data, "reset_plus_button", style="danger"),
        ],
    ]
    if include_admin_pm_controls:
        rows.append([
            _schedule_keyboard_button(bot_data, "clear_all_button", style="success"),
            _schedule_keyboard_button(bot_data, "reset_plus_all_button", style="success"),
        ])
        rows.append([
            _schedule_keyboard_button(
                bot_data,
                "monthly_all_clear_button",
                style="danger",
            ),
        ])
    if include_schedule:
        rows.append([
            _schedule_keyboard_button(
                bot_data,
                "deposit_report_button",
                style="primary",
            ),
        ])
        rows.append([
            _schedule_keyboard_button(
                bot_data,
                "monthly_total_button",
                style="primary",
            ),
        ])
        rows.append([
            _schedule_keyboard_button(
                bot_data,
                "schedule_menu_button",
                style="primary",
            ),
        ])
    rows.append([
        _schedule_keyboard_button(
            bot_data,
            "number_words_button",
            style="primary",
        )
    ])
    return ReplyKeyboardMarkup(
        rows,
        resize_keyboard=True,
        one_time_keyboard=False,
    )


async def ensure_reply_keyboard(update: Update, context: CallbackContext) -> None:
    """Show the persistent keyboard when a chat first becomes active."""
    message = update.message
    if not message or not update.effective_chat:
        return

    text = (message.text or "").strip()
    if re.match(r"^/(?:start|menu)(?:@\w+)?(?:\s|$)", text, re.IGNORECASE):
        return
    if context.chat_data.get("reply_keyboard_version") == MAIN_REPLY_KEYBOARD_VERSION:
        return

    context.chat_data["reply_keyboard_sent"] = True
    context.chat_data["reply_keyboard_version"] = MAIN_REPLY_KEYBOARD_VERSION
    bot_data = context.application.bot_data
    include_schedule = update.effective_chat.type in {"group", "supergroup"}
    user = update.effective_user
    include_admin_pm_controls = (
        update.effective_chat.type == "private"
        and user is not None
        and user.id in ADMIN_IDS
    )
    await message.reply_text(
        "Menu",
        reply_markup=_main_reply_keyboard(
            bot_data,
            include_schedule=include_schedule,
            include_admin_pm_controls=include_admin_pm_controls,
        ),
    )


async def main_menu_command(
    update: Update, context: CallbackContext, show_welcome: bool = False
) -> None:
    await save_chat_id(update.effective_chat.id, context, update.effective_chat.type)
    context.chat_data["reply_keyboard_sent"] = True
    context.chat_data["reply_keyboard_version"] = MAIN_REPLY_KEYBOARD_VERSION
    bot_data = context.application.bot_data
    include_schedule = update.effective_chat.type in {"group", "supergroup"}
    user = update.effective_user
    include_admin_pm_controls = (
        update.effective_chat.type == "private"
        and user is not None
        and user.id in ADMIN_IDS
    )
    reply_markup = _main_reply_keyboard(
        bot_data,
        include_schedule=include_schedule,
        include_admin_pm_controls=include_admin_pm_controls,
    )
    if show_welcome:
        user_name = update.effective_user.full_name if update.effective_user else "User"
        bot_username = context.bot.username

        # Load dynamic buttons; initialise defaults on first run
        if 'start_buttons' not in context.application.bot_data:
            context.application.bot_data['start_buttons'] = [
                {"text": "🔞 Blue Bot", "url": "https://t.me/blue_xxx69_bot?start=7157442403"},
                {"text": "📝 Note bot", "url": "https://t.me/chanmyae1539_bot?start=ref_7196380140"},
            ]
            if context.application.persistence:
                await context.application.persistence.flush()
            save_bot_config_to_mongo(context.application.bot_data)

        inline_rows = [
            [InlineKeyboardButton("➕ Add me to your chat!", url=f"https://t.me/{bot_username}?startgroup=true", style="primary")],
        ]
        for btn in context.application.bot_data['start_buttons']:
            inline_rows.append([_start_button_markup(btn)])

        inline_kb = InlineKeyboardMarkup(inline_rows)
        await _reply_custom(
            update.message, context.application.bot_data, "welcome",
            reply_markup=inline_kb, name=user_name
        )
    await update.message.reply_text("Menu", reply_markup=reply_markup)


async def number_words_start(update: Update, context: CallbackContext) -> int:
    bot_data = context.application.bot_data
    link = bot_data.get("number_words_link")
    reply_markup = None
    if link:
        button_label = "🔢 Open Number to Words Converter"
        button_kwargs = {
            "url": link,
            "style": "primary",
        }
        custom_emoji_id = _get_first_custom_emoji_id(
            bot_data, "number_words_prompt"
        )
        if custom_emoji_id:
            button_label = "Open Number to Words Converter"
            button_kwargs["icon_custom_emoji_id"] = custom_emoji_id
        reply_markup = InlineKeyboardMarkup([[
            InlineKeyboardButton(
                button_label,
                **button_kwargs,
            )
        ]])
    await _reply_custom(
        update.message,
        bot_data,
        "number_words_prompt",
        reply_markup=reply_markup,
    )
    return ConversationHandler.END


async def main_menu_text_handler(update: Update, context: CallbackContext) -> None:
    """Route current and legacy customizable reply-keyboard labels to their original actions."""
    # Defensive guard: delegated button commands require a normal incoming
    # message. Ignore updates that do not carry update.message.
    message = getattr(update, "message", None)
    if message is None or not message.text:
        return

    handlers = {
        "showdata_button": show_data,
        "deposit_report_button": deposit_report,
        "monthly_total_button": monthly_total_command,
        "monthly_all_clear_button": monthly_all_clear_start,
        "total_plus_button": total_plus_command,
        "clear_data_button": clear_data,
        "reset_plus_button": reset_plus_command,
        "clear_all_button": admin_clearall_command,
        "reset_plus_all_button": admin_resetplusall_command,
    }
    text = _normalize_schedule_keyboard_text(message.text)
    bot_data = context.application.bot_data
    for key, handler in handlers.items():
        if text in _schedule_keyboard_labels(bot_data, key):
            await handler(update, context)
            return


# ============================================================
# START BUTTON MANAGEMENT  (Admin only)
# ============================================================

async def _save_start_button(update: Update, context: CallbackContext,
                             raw: str, entities_raw=None) -> bool:
    """Validate and persist one start button from text plus URL."""
    if '|' not in raw:
        await update.message.reply_text(
            "📌 <b>Format:</b> animated emoji + button name | URL\n\n"
            "ဥပမာ — animated emoji ကို အရင်ထည့်ပြီး:\n"
            "<code>🎮 Game Bot | https://t.me/gamebot</code>\n\n"
            "Premium animated emoji ထည့်ထားရင် ၎င်း၏ Telegram custom_emoji_id "
            "ကို button icon အဖြစ် သုံးပါမယ်။",
            parse_mode='HTML'
        )
        return False

    parts = raw.split('|', 1)
    text = parts[0].strip()
    url = parts[1].strip()

    if not text or not url:
        await update.message.reply_text("❌ Text နှင့် URL နှစ်ခုလုံး ထည့်ပေးပါ။")
        return False
    if not (url.startswith('http://') or url.startswith('https://')):
        await update.message.reply_text("❌ URL သည် http:// သို့မဟုတ် https:// ဖြင့် စရမည်။")
        return False

    entity, custom_emoji_id = _first_custom_emoji_entity(entities_raw)
    if entity and custom_emoji_id:
        # The dedicated icon field renders the emoji before the label.
        # Remove its source glyph so the button does not show it twice.
        prefix = parts[0]
        prefix_start = raw.find(prefix)
        if prefix_start >= 0:
            entity_in_prefix = dict(entity)
            entity_in_prefix["offset"] = max(
                0,
                int(entity.get("offset", 0)) -
                _utf16_len(raw[:prefix_start]),
            )
            cleaned_prefix = _remove_entity_from_text(prefix, entity_in_prefix)
            text = cleaned_prefix.strip()

    buttons = context.application.bot_data.setdefault('start_buttons', [])
    button = {"text": text, "url": url, "style": "success"}
    if custom_emoji_id:
        button["icon_custom_emoji_id"] = custom_emoji_id
    buttons.append(button)
    if context.application.persistence:
        await context.application.persistence.flush()
    save_bot_config_to_mongo(context.application.bot_data)

    icon_note = " ✨ Custom emoji icon သိမ်းဆည်းပြီး" if custom_emoji_id else ""
    await update.message.reply_text(
        f"✅ Button ထည့်ပြီးပါပြီ!{icon_note}\n\n"
        f"🔘 <b>{text}</b>\n🔗 {url}\n\n"
        f"စုစုပေါင်း buttons: {len(buttons)} ခု",
        parse_mode='HTML'
    )
    return True


async def addbutton_command(update: Update, context: CallbackContext) -> int:
    """Admin: /addbutton, then send `text | url` with optional custom emoji."""
    if update.effective_user.id not in ADMIN_IDS:
        return ConversationHandler.END
    if update.effective_chat.type != 'private':
        await update.message.reply_text("❌ Bot PM ထဲတွင်သာ အသုံးပြုနိုင်သည်။")
        return ConversationHandler.END

    if not context.args:
        await update.message.reply_text(
            "🔘 <b>Start button အသစ်ထည့်ရန်</b>\n\n"
            "နောက် message တစ်ခုမှာ button text နှင့် URL ကို ပို့ပါ:\n"
            "<code>animated emoji Game Bot | https://t.me/gamebot</code>\n\n"
            "Premium animated emoji ကို အစမှာ ထည့်ပါက Telegram custom_emoji_id "
            "ကို button icon အဖြစ် သိမ်းပါမယ်။\n"
            "<i>/cancel — ဖျက်သိမ်း</i>",
            parse_mode='HTML'
        )
        return STARTBTN_AWAIT

    raw = update.message.text or ""
    command_match = re.match(r"^/\S+", raw)
    content = raw[command_match.end():] if command_match else raw
    entities_raw = None
    if update.message.entities:
        entities_raw = [entity.to_dict() for entity in update.message.entities]
        if command_match:
            entities_raw = _shift_entities_left(
                entities_raw,
                _utf16_len(raw[:command_match.end()]),
            )
    await _save_start_button(update, context, content, entities_raw)
    return ConversationHandler.END


async def addbutton_receive(update: Update, context: CallbackContext) -> int:
    """Receive button text/URL and preserve its custom emoji entity."""
    if update.effective_user.id not in ADMIN_IDS:
        return ConversationHandler.END
    if update.effective_chat.type != 'private':
        await update.message.reply_text("❌ Bot PM ထဲတွင်သာ အသုံးပြုနိုင်သည်။")
        return ConversationHandler.END

    text = update.message.text or ""
    if text.strip() in ("/cancel", "cancel"):
        await update.message.reply_text("❌ Button ထည့်ခြင်းကို ဖျက်သိမ်းလိုက်ပါသည်။")
        return ConversationHandler.END

    entities_raw = None
    if update.message.entities:
        entities_raw = [entity.to_dict() for entity in update.message.entities]
    await _save_start_button(update, context, text, entities_raw)
    return ConversationHandler.END


async def removebutton_command(update: Update, context: CallbackContext) -> None:
    """Admin: /removebutton — show inline keyboard to pick a button to delete"""
    if update.effective_user.id not in ADMIN_IDS:
        return
    if update.effective_chat.type != 'private':
        await update.message.reply_text("❌ Bot PM ထဲတွင်သာ အသုံးပြုနိုင်သည်။")
        return

    buttons = context.application.bot_data.get('start_buttons', [])
    if not buttons:
        await update.message.reply_text("ℹ️ ဖျက်ရမည့် custom buttons မရှိသေးပါ။")
        return

    keyboard = []
    for i, btn in enumerate(buttons):
        button_label = f"🗑 {btn['text']}"
        custom_emoji_id = (
            btn.get("icon_custom_emoji_id")
            or btn.get("custom_emoji_id")
            or btn.get("customEmojiId")
        )
        button_kwargs = {"callback_data": f"rmbtn_{i}"}
        if custom_emoji_id:
            button_kwargs["icon_custom_emoji_id"] = str(custom_emoji_id)
        keyboard.append([InlineKeyboardButton(button_label, **button_kwargs)])
    keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data="rmbtn_cancel")])

    await update.message.reply_text(
        "🗑 <b>ဖျက်မည့် button ကိုရွေးပါ:</b>",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='HTML'
    )


async def removebutton_callback(update: Update, context: CallbackContext) -> None:
    """Callback for /removebutton inline keyboard."""
    query = update.callback_query
    await query.answer()

    if query.data == "rmbtn_cancel":
        await query.edit_message_text("❌ ဖျက်သိမ်းလိုက်ပါသည်။")
        return

    try:
        idx = int(query.data[len("rmbtn_"):])
    except ValueError:
        await query.edit_message_text("❌ Invalid callback.")
        return

    buttons = context.application.bot_data.get('start_buttons', [])
    if idx >= len(buttons):
        await query.edit_message_text("❌ Button မတွေ့ပါ (ဖျက်ပြီးသား ဖြစ်နိုင်သည်)။")
        return

    removed = buttons.pop(idx)
    if context.application.persistence:
        await context.application.persistence.flush()
    save_bot_config_to_mongo(context.application.bot_data)

    await query.edit_message_text(
        f"✅ Button ဖျက်ပြီးပါပြီ!\n\n🗑 <b>{removed['text']}</b>\n🔗 {removed['url']}\n\n"
        f"ကျန် buttons: {len(buttons)} ခု",
        parse_mode='HTML'
    )


async def listbuttons_command(update: Update, context: CallbackContext) -> None:
    """Admin: /listbuttons — show all current start buttons"""
    if update.effective_user.id not in ADMIN_IDS:
        return

    buttons = context.application.bot_data.get('start_buttons', [])
    if not buttons:
        await update.message.reply_text("ℹ️ Custom buttons မရှိသေးပါ။")
        return

    lines = [f"🔘 <b>Start Message Buttons</b> ({len(buttons)} ခု)\n"]
    for i, btn in enumerate(buttons, 1):
        lines.append(f"{i}. <b>{btn['text']}</b>\n   🔗 {btn['url']}")

    await update.message.reply_text(
        "\n".join(lines),
        parse_mode='HTML',
        disable_web_page_preview=True
    )


async def clear_data(update: Update, context: CallbackContext) -> None:
    message = _update_message(update)
    if message is None:
        logger.warning(
            "clear_data received an update without a replyable message: %s",
            getattr(update, "update_id", "unknown"),
        )
        return
    chat_id = str(update.effective_chat.id)
    today_key = get_data_key()
    await save_chat_id(update.effective_chat.id, context, update.effective_chat.type)

    # Check MongoDB first, then pickle fallback
    mg_entries = mg_load_group_data(chat_id, today_key)
    pickle_has = (
        'group_data' in context.application.bot_data
        and chat_id in context.application.bot_data['group_data']
        and today_key in context.application.bot_data['group_data'][chat_id]
    )
    phone_id_entries = _get_phone_id_report_entries(
        context.application.bot_data, chat_id, today_key
    )
    if not (mg_entries or pickle_has or phone_id_entries):
        await _reply_custom(message, context.application.bot_data,
                            "cleardata_empty", today=today_key)
        return

    bot_data = context.application.bot_data
    keyboard = InlineKeyboardMarkup([[
        _confirmation_button(
            bot_data, "confirm_button", "cleardata_confirm", "success"
        ),
        _confirmation_button(
            bot_data, "cancel_button", "cleardata_cancel", "danger"
        ),
    ]])
    await _reply_custom(
        message,
        bot_data,
        "cleardata_confirm",
        parse_mode="HTML",
        reply_markup=keyboard,
        today=today_key,
    )


async def cleardata_callback(update: Update, context: CallbackContext) -> None:
    query = update.callback_query
    await query.answer()

    if query.data == "cleardata_cancel":
        await _edit_custom(query, context.application.bot_data, "cleardata_cancelled")
        return

    if query.data != "cleardata_confirm" or not query.message:
        return

    chat_id = str(query.message.chat_id)
    today_key = get_data_key()

    # Delete only after the user explicitly confirms.
    mg_delete_group_data(chat_id, today_key)
    _delete_phone_id_report_entries(context.application.bot_data, chat_id, today_key)
    group_data = context.application.bot_data.get('group_data', {})
    if chat_id in group_data and today_key in group_data[chat_id]:
        del group_data[chat_id][today_key]
        if context.application.persistence:
            await context.application.persistence.flush()

    chat_id_int = int(chat_id)
    for k in [k for k in plus_counters if k[0] == chat_id_int]:
        del plus_counters[k]
    for k in [k for k in plus_counted_msgs if k[0] == chat_id_int]:
        del plus_counted_msgs[k]
    save_plus_data()

    for k in [k for k in data_msg_map if k[0] == chat_id_int]:
        del data_msg_map[k]
    clear_monthly_active_records(get_mongo_db(), chat_id)
    save_data_msg_map()

    await _edit_custom(
        query,
        context.application.bot_data,
        "cleardata_ok",
        today=today_key,
    )


async def admin_clearall_command(update: Update, context: CallbackContext) -> None:
    user = update.effective_user
    if not user or user.id not in ADMIN_IDS:
        message = _update_message(update)
        if message:
            await _reply_custom(
                message, context.application.bot_data, "owner_only_action_denied"
            )
        return
    if update.effective_chat.type != 'private':
        await update.message.reply_text("❌ Bot PM ထဲတွင်သာ အသုံးပြုနိုင်သည်။")
        return

    today_key = get_data_key()
    group_data = context.application.bot_data.get('group_data', {})
    db = get_mongo_db()
    mg_count = 0
    mg_phone_id_count = 0
    if db is not None:
        try:
            mg_count = db["group_data"].count_documents({"date_key": today_key})
            mg_phone_id_count = db["phone_id_reports"].count_documents({"date_key": today_key})
        except Exception:
            pass
    pickle_count = sum(1 for d in group_data.values() if today_key in d)
    phone_id_reports = context.application.bot_data.get("phone_id_reports", {})
    pickle_phone_id_count = sum(
        1 for days in phone_id_reports.values()
        if days.get(today_key)
    )
    total_count = max(mg_count, pickle_count, mg_phone_id_count, pickle_phone_id_count)
    has_data = total_count > 0

    if not has_data:
        await update.message.reply_text(f"ℹ️ ယနေ့ ({today_key}) ရှင်းလင်းစရာ data မရှိပါ။")
        return

    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton(
            "✅ Confirm",
            callback_data="adminall_clear_confirm",
            style="success",
        ),
        InlineKeyboardButton(
            "❌ Cancel",
            callback_data="adminall_cancel",
            style="danger",
        ),
    ]])
    await update.message.reply_text(
        f"⚠️ <b>Group အားလုံး ရှင်းလင်းမည်</b>\n\n"
        f"ယနေ့ ({today_key}) data ရှိသော group <b>{total_count}</b> ခု ကို ရှင်းမည်။\nဆက်လုပ်မည်လား?",
        parse_mode='HTML',
        reply_markup=keyboard
    )


async def admin_resetplusall_command(update: Update, context: CallbackContext) -> None:
    user = update.effective_user
    if not user or user.id not in ADMIN_IDS:
        message = _update_message(update)
        if message:
            await _reply_custom(
                message, context.application.bot_data, "owner_only_action_denied"
            )
        return
    if update.effective_chat.type != 'private':
        await update.message.reply_text("❌ Bot PM ထဲတွင်သာ အသုံးပြုနိုင်သည်။")
        return

    if not plus_counters:
        await update.message.reply_text("ℹ️ ရှင်းလင်းစရာ Plus counter မရှိပါ။")
        return

    chat_count = len(set(k[0] for k in plus_counters))
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton(
            "✅ Confirm",
            callback_data="adminall_resetplus_confirm",
            style="success",
        ),
        InlineKeyboardButton(
            "❌ Cancel",
            callback_data="adminall_cancel",
            style="danger",
        ),
    ]])
    await update.message.reply_text(
        f"⚠️ <b>Group အားလုံး Plus Counter Reset မည်</b>\n\nGroup <b>{chat_count}</b> ခု ကို reset မည်။\nဆက်လုပ်မည်လား?",
        parse_mode='HTML',
        reply_markup=keyboard
    )


async def adminall_callback(update: Update, context: CallbackContext) -> None:
    query = update.callback_query
    await query.answer()

    if query.from_user.id not in ADMIN_IDS:
        await query.edit_message_text("❌ Admin သာ ဤ action ကို ပြုလုပ်နိုင်သည်။")
        return

    data = query.data

    if data == "adminall_cancel":
        await query.edit_message_text("❌ ပယ်ဖျက်လိုက်ပါသည်။")
        return

    if data == "adminall_clear_confirm":
        today_key = get_data_key()
        group_data = context.application.bot_data.get('group_data', {})
        cleared_groups = 0

        # Clear from MongoDB
        db = get_mongo_db()
        if db is not None:
            try:
                result = db["group_data"].delete_many({"date_key": today_key})
                cleared_groups = result.deleted_count
            except Exception as e:
                logging.warning(f"MongoDB adminall clear error: {e}")
        _delete_phone_id_reports_for_date(
            context.application.bot_data, today_key, db=db
        )

        # Clear from pickle fallback
        for chat_id_str, days in list(group_data.items()):
            if today_key in days:
                del days[today_key]
                chat_id_int = int(chat_id_str)
                for k in [k for k in plus_counters if k[0] == chat_id_int]:
                    del plus_counters[k]
                for k in [k for k in plus_counted_msgs if k[0] == chat_id_int]:
                    del plus_counted_msgs[k]
                for k in [k for k in data_msg_map if k[0] == chat_id_int]:
                    del data_msg_map[k]
                clear_monthly_active_records(db, chat_id_str)
                if cleared_groups == 0:
                    cleared_groups += 1

        save_plus_data()
        save_data_msg_map()
        if context.application.persistence:
            await context.application.persistence.flush()

        await query.edit_message_text(
            f"✅ <b>ရှင်းလင်းမှု ပြီးပါပြီ</b>\n\nGroup <b>{cleared_groups}</b> ခု၏ ယနေ့ ({today_key}) data ရှင်းပြီးပါပြီ။",
            parse_mode='HTML'
        )
        return

    if data == "adminall_resetplus_confirm":
        chat_count = len(set(k[0] for k in plus_counters))
        key_count = len(list(plus_counters.keys()))
        for k in list(plus_counters.keys()):
            del plus_counters[k]
        for k in list(plus_counted_msgs.keys()):
            del plus_counted_msgs[k]
        save_plus_data()

        await query.edit_message_text(
            f"✅ <b>Plus Counter Reset ပြီးပါပြီ</b>\n\nGroup <b>{chat_count}</b> ခု (entries <b>{key_count}</b>) reset ပြုလုပ်ပြီးပါပြီ။",
            parse_mode='HTML'
        )
        return


async def show_data(update: Update, context: CallbackContext) -> None:
    message = _update_message(update)
    chat_id = str(update.effective_chat.id)
    today_key = get_data_key()
    await save_chat_id(update.effective_chat.id, context, update.effective_chat.type)

    # Load from MongoDB first, fallback to pickle
    collected_data_list = mg_load_group_data(chat_id, today_key)
    if not collected_data_list:
        collected_data_list = context.application.bot_data.get('group_data', {}).get(chat_id, {}).get(today_key, [])

    if not collected_data_list:
        await _reply_custom(message, context.application.bot_data,
                            "showdata_empty", today=today_key)
        return

    grouped_data: dict = {}
    for entry in collected_data_list:
        parts = entry.split('    ')
        khaifa_name = parts[1].strip() if len(parts) >= 2 else "N/A"
        key = khaifa_name.replace(" ", "").lower()
        grouped_data.setdefault(key, []).append(entry)

    parts_list = []
    separator = "------------------------------------"
    for i, (_, entries) in enumerate(sorted(grouped_data.items())):
        if i > 0:
            parts_list.append(separator)
        parts_list.append("\n\n".join(entries))

    response_text = "\n".join(parts_list)

    if len(response_text) > 4096:
        await message.reply_text("Warning: Data too long. Partial display:")
        await message.reply_text(response_text[:4000])
    else:
        await message.reply_text(response_text)

    _u = update.effective_user
    _mention = f"@{_u.username}" if (_u and _u.username) else (_u.full_name if _u else "User")
    await _reply_custom(message, context.application.bot_data,
                        "showdata_footer", parse_mode='HTML', mention=_mention)


def _extract_phone_id_values(full_text: str) -> tuple[str | None, str | None]:
    """Extract literal Phone Number and ID values from their own report lines."""
    def _field(pattern: str) -> str | None:
        match = re.search(
            pattern + r"[ \t]*[-:：][ \t]*([^\r\n]*)",
            full_text or "",
            re.IGNORECASE | re.MULTILINE,
        )
        if not match:
            return None
        value = match.group(1).strip()
        if not value or value.casefold() in {"-", "—", "–", "n/a", "na", "none"}:
            return None
        return value

    phone_number = _field(r"^[ \t]*Phone(?:[ \t]+number)?")
    id_number = _field(r"^[ \t]*ID(?:[ \t]+(?:number|no\.?))?")
    return phone_number, id_number


def _upsert_phone_id_report_entry(
    bot_data: dict,
    chat_id: str,
    date_key: str,
    source_message_id: int,
    phone_number: str | None,
    id_number: str | None,
) -> None:
    """Replace an edited message's row and retain one phone/ID pair per source report."""
    entries = _get_phone_id_report_entries(bot_data, chat_id, date_key)
    entries = [
        entry for entry in entries
        if entry.get("source_message_id") != int(source_message_id)
    ]
    if phone_number and id_number:
        entries.append({
            "source_message_id": int(source_message_id),
            "phone_number": str(phone_number),
            "id_number": str(id_number),
        })
    _save_phone_id_report_entries(bot_data, chat_id, date_key, entries)


def _remove_phone_id_report_entry(
    bot_data: dict,
    chat_id: str,
    date_key: str,
    source_message_id: int | str | None,
) -> bool:
    """Remove only the Deposit Report row created from one source Telegram message."""
    if source_message_id is None:
        return False
    try:
        target_message_id = int(source_message_id)
    except (TypeError, ValueError):
        return False

    entries = _get_phone_id_report_entries(bot_data, str(chat_id), str(date_key))
    remaining = []
    removed = False
    for entry in entries:
        try:
            entry_message_id = int(entry.get("source_message_id"))
        except (TypeError, ValueError):
            entry_message_id = None
        if entry_message_id == target_message_id:
            removed = True
        else:
            remaining.append(entry)

    if removed:
        _save_phone_id_report_entries(bot_data, str(chat_id), str(date_key), remaining)
    return removed


async def deposit_report(update: Update, context: CallbackContext) -> None:
    """Show today's Phone Number / ID pairs to any member of this group."""
    message = _update_message(update)
    chat = update.effective_chat
    if message is None or chat is None:
        return
    if chat.type not in {"group", "supergroup"}:
        await _reply_custom(
            message, context.application.bot_data, "deposit_report_group_only"
        )
        return

    chat_id = str(chat.id)
    today_key = get_data_key()
    await save_chat_id(chat.id, context, chat.type)
    entries = _get_phone_id_report_entries(
        context.application.bot_data, chat_id, today_key
    )
    valid_entries = [
        entry for entry in entries
        if entry.get("phone_number") and entry.get("id_number")
    ]
    if not valid_entries:
        await _reply_custom(
            message,
            context.application.bot_data,
            "deposit_report_empty",
            today=today_key,
        )
        return

    # Keep each pair together and split safely before Telegram's message limit.
    chunks: list[str] = []
    current = ""
    for entry in valid_entries:
        block = f"{entry['phone_number']}\n{entry['id_number']}"
        candidate = block if not current else f"{current}\n\n{block}"
        if len(candidate) > 3900 and current:
            chunks.append(current)
            current = block
        else:
            current = candidate
    if current:
        chunks.append(current)
    for chunk in chunks:
        await message.reply_text(chunk)


async def extract_and_save_data(update: Update, context: CallbackContext) -> None:
    if not update.message:
        return

    chat_id = str(update.effective_chat.id)
    await save_chat_id(update.effective_chat.id, context, update.effective_chat.type)

    full_text = update.message.text or update.message.caption
    if not full_text:
        return

    required_fields_present = all(
        re.search(field, full_text, re.IGNORECASE)
        for field in ["Khaifa", "Date"]
    )
    if not required_fields_present:
        return

    khaifa_match = re.search(r"(?:Khaifa|Khat)\s*[-\]]?\s*(.+?)(?:\r?\n|$)", full_text, re.IGNORECASE | re.DOTALL)
    extracted_khaifa = khaifa_match.group(1).strip() if khaifa_match else "N/A"

    date_match = re.search(r"Date\s*[-\]]?\s*(.+?)(?:\n|$)", full_text, re.IGNORECASE | re.DOTALL)
    extracted_date = date_match.group(1).strip() if date_match else "N/A"

    email_phone_match = re.search(r"(?:Gmail|Email|Phone number|Phone)\s*[-\]]?\s*(.+?)(?:\n|$)", full_text, re.IGNORECASE | re.DOTALL)
    extracted_email_phone = email_phone_match.group(1).strip() if email_phone_match else "N/A"

    stored_entry = f"{extracted_date}    {extracted_khaifa}    {extracted_email_phone}"

    today_key = get_data_key()
    phone_number, id_number = _extract_phone_id_values(full_text)
    _upsert_phone_id_report_entry(
        context.application.bot_data,
        chat_id,
        today_key,
        update.message.message_id,
        phone_number,
        id_number,
    )

    # Save to MongoDB (primary)
    existing = mg_load_group_data(chat_id, today_key)
    existing.append(stored_entry)
    mg_save_group_data(chat_id, today_key, existing)

    # Keep a separate month-to-date count. Only Khaifa + source message ID
    # are stored; private client fields are not copied to this collection.
    monthly_record_id = None
    if update.effective_chat and update.effective_chat.type in {"group", "supergroup"}:
        monthly_record_id = save_monthly_total_record(
            get_mongo_db(), chat_id, update.message.message_id, extracted_khaifa
        )
        if extracted_khaifa and extracted_khaifa.strip() not in {"-", "—", "–"} and monthly_record_id is None:
            logging.error(
                "Monthly Total save failed for group %s message %s",
                chat_id, update.message.message_id,
            )

    # Also keep pickle in sync (fallback)
    if 'group_data' not in context.application.bot_data:
        context.application.bot_data['group_data'] = {}
    if chat_id not in context.application.bot_data['group_data']:
        context.application.bot_data['group_data'][chat_id] = {}
    if today_key not in context.application.bot_data['group_data'][chat_id]:
        context.application.bot_data['group_data'][chat_id][today_key] = []
    context.application.bot_data['group_data'][chat_id][today_key].append(stored_entry)

    if context.application.persistence:
        await context.application.persistence.flush()

    sent_msg = await update.message.reply_text(stored_entry)

    # Track bot reply msg so (-) reply can delete this entry
    data_msg_map[(int(chat_id), sent_msg.message_id)] = {
        "entry": stored_entry,
        "date_key": today_key,
        "chat_id": chat_id,
        "source_message_id": update.message.message_id,
        "monthly_record_id": monthly_record_id,
    }
    save_data_msg_map()

# ============================================================
# FEEDBACK
# ============================================================

async def start_feedback(update: Update, context: CallbackContext) -> int:
    await _reply_custom(
        update.message,
        context.application.bot_data,
        "feedback_prompt",
    )
    return FEEDBACK_AWAITING


async def process_feedback(update: Update, context: CallbackContext) -> int:
    user = update.effective_user
    message = update.effective_message
    feedback_text = getattr(message, "text", None)

    # MessageHandler can receive updates whose payload is not in update.message
    # (for example, an edited message). Never dereference a missing message/text.
    if message is None or not isinstance(feedback_text, str) or not feedback_text.strip():
        logging.warning(
            "Ignored feedback update without a text message (user_id=%s, update_id=%s)",
            getattr(user, "id", None),
            getattr(update, "update_id", None),
        )
        if message is not None:
            await message.reply_text(
                "⚠️ Please send your feedback as a text message, or use /cancel to stop."
            )
        return FEEDBACK_AWAITING

    if user is None:
        logging.warning(
            "Ignored feedback update without an effective user (update_id=%s)",
            getattr(update, "update_id", None),
        )
        await message.reply_text(
            "⚠️ I couldn't identify your account. Please send your feedback again."
        )
        return FEEDBACK_AWAITING

    for admin_id in ADMIN_IDS:
        try:
            await context.application.bot.send_message(
                chat_id=admin_id,
                text=(
                    "📩 <b>[NEW FEEDBACK]</b>\n"
                    f"From: {html_escape(user.full_name)} "
                    f"(@{html_escape(user.username or 'no username')} - ID: {user.id})"
                    f"\n\n{html_escape(feedback_text)}"
                ),
                parse_mode="HTML",
            )
        except Exception:
            pass

    await _reply_custom(
        message,
        context.application.bot_data,
        "feedback_sent",
    )
    return ConversationHandler.END


async def cancel_conversation(update: Update, context: CallbackContext) -> int:
    await _reply_custom(
        update.message,
        context.application.bot_data,
        "cancelled",
    )
    return ConversationHandler.END


# ============================================================
# BROADCAST
# ============================================================

async def broadcast_start(update: Update, context: CallbackContext) -> int:
    if update.effective_user.id not in ADMIN_IDS:
        await update.message.reply_text("Admin only.")
        return ConversationHandler.END

    users = context.application.bot_data.get('users', set())
    groups = context.application.bot_data.get('groups', set())

    if not users and not groups:
        await update.message.reply_text("No tracked users or groups found.")
        return ConversationHandler.END

    if context.args and context.args[0].lower() == "all":
        target_ids = sorted(set(users) | set(groups), key=str)
        context.user_data['target_broadcast_id'] = "ALL"
        context.user_data['target_broadcast_ids'] = target_ids
        context.user_data['target_name'] = f"all chats ({len(target_ids)})"
        await update.message.reply_text(
            f"📢 <b>{len(target_ids)} ခုလုံး</b> သို့ ပေးပို့ရန် message ကို forward "
            "သို့မဟုတ် ရိုက်ထည့်ပါ။\n(/cancel ဖြင့် ရပ်နိုင်)",
            parse_mode='HTML'
        )
        return BROADCAST_AWAITING_MESSAGE

    keyboard = []
    for user_id in sorted(list(users)):
        try:
            user = await context.application.bot.get_chat(chat_id=user_id)
            name = user.full_name or f"User {user_id}"
        except Exception:
            name = f"User {user_id}"
        keyboard.append([InlineKeyboardButton(f"👤 {name} ({user_id})", callback_data=f'bcast_id_{user_id}')])

    for group_id in sorted(list(groups)):
        try:
            chat = await context.application.bot.get_chat(chat_id=group_id)
            name = chat.title or f"Group {group_id}"
        except Exception:
            name = f"Group {group_id}"
        keyboard.append([InlineKeyboardButton(f"👥 {name} ({group_id})", callback_data=f'bcast_id_{group_id}')])

    keyboard.append([InlineKeyboardButton("❌ Cancel", callback_data='bcast_cancel')])

    await update.message.reply_text(
        "📢 Broadcast — ပေးပို့မည့် chat ရွေးချယ်ပါ:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return BROADCAST_SELECT_CHAT


async def broadcast_select_chat(update: Update, context: CallbackContext) -> int:
    query = update.callback_query
    await query.answer()

    target_id_str = query.data[len('bcast_id_'):]
    context.user_data['target_broadcast_id'] = target_id_str

    try:
        chat = await context.application.bot.get_chat(chat_id=target_id_str)
        context.user_data['target_name'] = chat.title or chat.full_name
    except Exception:
        context.user_data['target_name'] = f"Chat {target_id_str}"

    await query.edit_message_text(
        f"✅ <b>{context.user_data['target_name']}</b> သို့ ပေးပို့ရန် ရွေးပြီး။\n\nMessage ကို forward (သို့) ရိုက်ထည့်ပါ။\n(/cancel ဖြင့် ရပ်နိုင်)",
        parse_mode='HTML'
    )
    return BROADCAST_AWAITING_MESSAGE


async def broadcast_await_message(update: Update, context: CallbackContext) -> int:
    msg = update.message
    context.user_data['broadcast_msg_id'] = msg.message_id
    context.user_data['broadcast_from_chat'] = msg.chat_id
    target_name = context.user_data.get('target_name', 'Chat')

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Confirm Send", callback_data='bcast_confirm')],
        [InlineKeyboardButton("❌ Cancel", callback_data='bcast_cancel')]
    ])
    await msg.reply_text(
        f"📨 <b>{target_name}</b> သို့ ပေးပို့ရန် သေချာပါသလား?",
        reply_markup=keyboard,
        parse_mode='HTML'
    )
    return BROADCAST_CONFIRMATION


async def broadcast_confirm(update: Update, context: CallbackContext) -> int:
    query = update.callback_query
    await query.answer()

    target_id = context.user_data.pop('target_broadcast_id', None)
    target_ids = context.user_data.pop('target_broadcast_ids', None)
    msg_id = context.user_data.pop('broadcast_msg_id', None)
    from_chat = context.user_data.pop('broadcast_from_chat', None)
    target_name = context.user_data.pop('target_name', 'Unknown')

    if not target_id or not msg_id or not from_chat:
        await query.edit_message_text("❌ အချက်အလက်မပြည့်စုံ။")
        return ConversationHandler.END

    if target_id == "ALL":
        sent_count = 0
        failed_count = 0
        targets = target_ids or []
        for chat_id in targets:
            try:
                await context.application.bot.copy_message(
                    chat_id=chat_id, from_chat_id=from_chat, message_id=msg_id
                )
                sent_count += 1
                # Stay below Telegram's broadcast rate limit.
                await asyncio.sleep(0.05)
            except Exception as e:
                failed_count += 1
                logger.warning("Broadcast to %s failed: %s", chat_id, e)

        result = (
            f"✅ <b>Broadcast ပြီးပါပြီ။</b>\n"
            f"ပို့ပြီး: <b>{sent_count}</b> ခု\n"
            f"မပို့နိုင်: <b>{failed_count}</b> ခု"
        )
        await query.edit_message_text(result, parse_mode='HTML')
    else:
        try:
            await context.application.bot.copy_message(
                chat_id=target_id, from_chat_id=from_chat, message_id=msg_id
            )
            await query.edit_message_text(f"✅ <b>{target_name}</b> ထံ ပေးပို့ပြီးပါပြီ။", parse_mode='HTML')
        except Exception as e:
            await query.edit_message_text(f"❌ Error: {e}")

    return ConversationHandler.END


async def broadcast_cancel(update: Update, context: CallbackContext) -> int:
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text("❌ Broadcast ဖျက်သိမ်းလိုက်ပါသည်။")
    elif update.message:
        await update.message.reply_text("❌ Broadcast cancelled.")
    for key in [
        'target_broadcast_id', 'target_broadcast_ids',
        'broadcast_msg_id', 'broadcast_from_chat', 'target_name'
    ]:
        context.user_data.pop(key, None)
    return ConversationHandler.END


# ============================================================
# ADMIN PANEL
# ============================================================

async def list_users(update: Update, context: CallbackContext) -> None:
    if update.effective_user.id not in ADMIN_IDS:
        return

    users = context.application.bot_data.get('users', set())
    if not users:
        await update.message.reply_text("👤 PM user မရှိသေးပါ။")
        return

    lines = [f"👤 <b>PM Users</b> ({len(users)} ဦး)\n"]
    for uid in sorted(list(users)):
        try:
            chat = await context.application.bot.get_chat(chat_id=uid)
            name = chat.full_name or f"User {uid}"
            username = f" (@{chat.username})" if chat.username else ""
            lines.append(f"• {name}{username} — <code>{uid}</code>")
        except Exception:
            lines.append(f"• User <code>{uid}</code>")

    await update.message.reply_text("\n".join(lines), parse_mode='HTML')


async def list_groups(update: Update, context: CallbackContext) -> None:
    if update.effective_user.id not in ADMIN_IDS:
        return

    groups = context.application.bot_data.get('groups', set())
    if not groups:
        await update.message.reply_text("Bot က group မှာ မရှိသေးပါ။")
        return

    await update.message.reply_text("📋 Tracked Groups:")
    for group_id in list(groups):
        try:
            chat = await context.application.bot.get_chat(chat_id=group_id)
            group_name = chat.title
        except Exception:
            group_name = "Unknown Group"

        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("🗑️ Clear Data", callback_data=f'admin_clear_{group_id}'),
            InlineKeyboardButton("❌ Cancel", callback_data='admin_cancel')
        ]])
        await context.application.bot.send_message(
            chat_id=update.effective_chat.id,
            text=f"<b>{group_name}</b> ({group_id})",
            reply_markup=keyboard,
            parse_mode='HTML'
        )


async def clear_group_data_callback(update: Update, context: CallbackContext) -> None:
    query = update.callback_query
    await query.answer()

    if query.from_user.id not in ADMIN_IDS:
        await query.edit_message_text("Admin only.")
        return

    group_id_to_clear = query.data.split('_')[2]
    chat_id_str = str(group_id_to_clear)

    mg_delete_all_group_data(chat_id_str)
    _delete_all_phone_id_reports_for_chat(context.application.bot_data, chat_id_str)
    if 'group_data' in context.application.bot_data and chat_id_str in context.application.bot_data['group_data']:
        del context.application.bot_data['group_data'][chat_id_str]
        if context.application.persistence:
            await context.application.persistence.flush()
        try:
            chat = await context.application.bot.get_chat(chat_id=group_id_to_clear)
            group_name = chat.title
        except Exception:
            group_name = "Unknown Group"
        await query.edit_message_text(f"✅ {group_name} ({group_id_to_clear}) data ရှင်းပြီးပါပြီ။")
    else:
        await query.edit_message_text(f"No data for group {group_id_to_clear}.")


async def cancel_group_action(update: Update, context: CallbackContext) -> None:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("❌ Cancelled.")


async def stats(update: Update, context: CallbackContext) -> None:
    if update.effective_user.id not in ADMIN_IDS:
        return

    user_count = len(context.application.bot_data.get('users', set()))
    group_count = len(context.application.bot_data.get('groups', set()))

    duplicates = get_all_duplicate_ids()
    dup_count = len(duplicates)

    dup_preview = ""
    if duplicates:
        top5 = duplicates[:5]
        lines = []
        for d in top5:
            lines.append(f"  • <code>{d['id']}</code> ({d['poster_count']} posters)")
        dup_preview = "\n\n🔁 <b>Top Duplicate IDs:</b>\n" + "\n".join(lines)
        if dup_count > 5:
            dup_preview += f"\n  ... နှင့် {dup_count - 5} ခု ထပ်ရှိ"

    await update.message.reply_text(
        f"📊 <b>Bot Statistics</b>\n\n"
        f"👤 Users (PM): {user_count}\n"
        f"👥 Groups: {group_count}\n\n"
        f"🆔 Duplicate IDs: {dup_count}"
        f"{dup_preview}",
        parse_mode='HTML'
    )


async def admin_command(update: Update, context: CallbackContext) -> None:
    if update.effective_user.id not in ADMIN_IDS:
        return

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Stats", callback_data='adm_stats'),
         InlineKeyboardButton("👥 Groups", callback_data='adm_groups')],
        [InlineKeyboardButton("📢 Broadcast", callback_data='adm_broadcast')],
        [InlineKeyboardButton("🆔 Duplicate IDs", callback_data='adm_duplicates')],
        [InlineKeyboardButton("⚙️ Bot Settings", callback_data='adm_botsettings')],
        [InlineKeyboardButton("❌ Close", callback_data='adm_close')],
    ])
    await update.message.reply_text("🔧 <b>Admin Panel</b>", parse_mode='HTML', reply_markup=keyboard)


async def admin_panel_callback(update: Update, context: CallbackContext) -> None:
    query = update.callback_query
    await query.answer()

    if query.from_user.id not in ADMIN_IDS:
        await query.edit_message_text("❌ Admin only.")
        return

    data = query.data
    if data == 'adm_close':
        await query.edit_message_text("✅ Closed.")
    elif data == 'adm_stats':
        user_count = len(context.application.bot_data.get('users', set()))
        group_count = len(context.application.bot_data.get('groups', set()))
        dup_count = len(get_all_duplicate_ids())
        await query.edit_message_text(
            f"📊 Users: {user_count}\nGroups: {group_count}\n🔁 Duplicates: {dup_count}"
        )
    elif data == 'adm_groups':
        groups = context.application.bot_data.get('groups', set())
        await query.edit_message_text(f"👥 Groups: {len(groups)}\n/listgroups ဖြင့် details ကြည့်ပါ။")
    elif data == 'adm_broadcast':
        await query.edit_message_text("📢 /broadcast command သုံးပါ။")
    elif data == 'adm_duplicates':
        duplicates = get_all_duplicate_ids()
        if not duplicates:
            await query.edit_message_text("✅ Duplicate ID မရှိပါ။")
        else:
            lines = [f"🔁 <b>Duplicate IDs</b> ({len(duplicates)} ခု)\n"]
            for i, dup in enumerate(duplicates[:10], 1):
                poster_names = ", ".join(dup['posters'])
                lines.append(f"{i}. <code>{dup['id']}</code> — {dup['poster_count']} posters\n   {poster_names}")
            if len(duplicates) > 10:
                lines.append(f"... နှင့် {len(duplicates) - 10} ခု ထပ်ရှိ")
            await query.edit_message_text("\n".join(lines), parse_mode='HTML')
    elif data == 'adm_botsettings':
        await _bot_settings_inline(query, context)


async def _bot_settings_inline(query, context: CallbackContext) -> int:
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton('✏️ Bot Name', callback_data='admbs_name'),
            InlineKeyboardButton('📝 Short About', callback_data='admbs_about'),
        ],
        [
            InlineKeyboardButton('📄 Description', callback_data='admbs_desc'),
        ],
        [
            InlineKeyboardButton('🖼️ Profile Photo', callback_data='admbs_photo'),
        ],
        [InlineKeyboardButton('❌ Cancel', callback_data='admbs_cancel')],
    ])
    await query.edit_message_text(
        '⚙️ <b>Bot Settings</b>\n━━━━━━━━━━━━━━━━━━━━\n'
        'ပြောင်းလဲလိုသည့် setting ကိုနှိပ်ပါ:\n\n'
        '• <b>Bot Name</b> — Telegram တွင်ပြသောနာမည်\n'
        '• <b>Short About</b> — Profile အကျဉ်းချုပ်\n'
        '• <b>Description</b> — Bot ဖွင့်သောအခါ ပြသောဖော်ပြချက်\n'
        '• <b>Profile Photo</b> — Bot ၏ profile ပုံ ပြောင်းလဲ',
        parse_mode='HTML',
        reply_markup=keyboard
    )
    return BOT_SETTINGS_SELECT


async def bot_settings_menu(update: Update, context: CallbackContext) -> int:
    query = update.callback_query
    await query.answer()
    return await _bot_settings_inline(query, context)


async def bot_settings_select(update: Update, context: CallbackContext) -> int:
    query = update.callback_query
    await query.answer()
    field = query.data[len('admbs_'):]
    context.user_data['admbs_field'] = field
    if field == 'photo':
        await query.edit_message_text('🖼️ Bot profile ပုံ ပြောင်းလဲရန် ဓာတ်ပုံ တစ်ပုံ ပေးပို့ပါ:\n(/cancel ဖြင့် ရပ်)')
        return BOT_SETTINGS_PHOTO
    labels = {'name': 'Name', 'about': 'About', 'desc': 'Description'}
    await query.edit_message_text(f"✏️ New {labels.get(field, field)} ရိုက်ထည့်ပါ:\n(/cancel ဖြင့် ရပ်)")
    return BOT_SETTINGS_AWAITING


async def bot_settings_apply(update: Update, context: CallbackContext) -> int:
    field = context.user_data.pop('admbs_field', None)
    text = update.message.text.strip()
    try:
        if field == 'name':
            await context.application.bot.set_my_name(text)
        elif field == 'about':
            await context.application.bot.set_my_short_description(text)
        elif field == 'desc':
            await context.application.bot.set_my_description(text)
        labels = {'name': 'Name', 'about': 'Short About', 'desc': 'Description'}
        await update.message.reply_text(
            f"✅ Bot <b>{labels.get(field, field)}</b> ‘{text}’ သိုပြောင်ပြီးပီးပီးပာပြီးသည်၊",
            parse_mode='HTML'
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")
    return ConversationHandler.END


async def bot_settings_photo_receive(update: Update, context: CallbackContext) -> int:
    msg = update.message
    if not msg.photo:
        await msg.reply_text('❌ ဓာတ်ပုံ မဟုတ်ပါ။ ဓာတ်ပုံ တစ်ပုံ ပေးပို့ပါ:')
        return BOT_SETTINGS_PHOTO
    photo_file_id = msg.photo[-1].file_id
    try:
        photo_file = await context.application.bot.get_file(photo_file_id)
        photo_bytes = await photo_file.download_as_bytearray()
        response = requests.post(
            f'https://api.telegram.org/bot{TOKEN}/setMyPhoto',
            files={'photo': ('photo.jpg', bytes(photo_bytes), 'image/jpeg')}
        )
        if response.ok:
            await msg.reply_text('✅ Bot profile ပုံ ပြောင်းလဲပြီးပါပြီ! 🖼️')
        else:
            err_msg = response.json().get('description', 'Unknown error')
            await msg.reply_text(f'❌ Error: {err_msg}')
    except Exception as e:
        await msg.reply_text(f'❌ Error: {e}')
    return ConversationHandler.END


async def bot_settings_cancel(update: Update, context: CallbackContext) -> int:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("❌ ဖျက်သိမ်းလိုက်ပါသည်။")
    return ConversationHandler.END


# ============================================================
# DEPOSIT REPORT SYSTEM
# ============================================================
DEPOSIT_REPORT_KEY = 'deposit_reports'
WHATSAPP_REPORT_KEY = 'whatsapp_reports'


def _make_deposit_entry(jie: float, shou: float, section: str, msg_id: int, user_id=None) -> dict:
    return {'jie': jie, 'shou': shou, 'section': section, 'msg_id': msg_id, 'user_id': user_id, 'parser_version': 2}


def _upsert_deposit_entry(day_list: list, entry: dict) -> None:
    uid = entry.get('user_id')
    mid = entry.get('msg_id')
    key_fn = (lambda o: o.get('user_id') == uid) if uid else (lambda o: o.get('msg_id') == mid)
    for i, old in enumerate(day_list):
        if key_fn(old):
            day_list[i] = entry
            return
    day_list.append(entry)


def _parse_number_field(pattern: str, chunk: str):
    m = re.search(pattern + r'\s*([^\n]+)', chunk)
    if not m:
        return None
    raw = m.group(1).strip()
    eq_m = re.search(r'=\s*(\d+(?:\.\d+)?)', raw)
    if eq_m:
        return float(eq_m.group(1))
    num_m = re.search(r'(\d+(?:\.\d+)?)', raw)
    return float(num_m.group(1)) if num_m else None


def _parse_number_field_strict(pattern: str, chunk: str):
    m = re.search(pattern + r'[^\S\n]*([^\n]*)', chunk)
    if not m:
        return None
    raw = m.group(1).strip()
    if not raw:
        return None
    num_m = re.search(r'^\s*(\d+(?:\.\d+)?)\s*$', raw)
    return float(num_m.group(1)) if num_m else None


def _parse_deposit_form(text: str):
    required_patterns = [r'接电报\s*[：:]', r'首冲\s*[：:]', r'👉\s*second', r'👉\s*third', r'👉\s*last']
    if not all(re.search(p, text, re.IGNORECASE) for p in required_patterns):
        return None

    second_m = re.search(r'👉\s*second', text, re.IGNORECASE)
    third_m = re.search(r'👉\s*third', text, re.IGNORECASE)
    last_m = re.search(r'👉\s*last', text, re.IGNORECASE)
    if not (second_m and third_m and last_m):
        return None

    slices = {
        'first': text[:second_m.start()],
        'second': text[second_m.start():third_m.start()],
        'third': text[third_m.start():last_m.start()],
        'last': text[last_m.start():],
    }

    def _extract(chunk):
        jie = _parse_number_field(r'接电报\s*[：:]', chunk)
        shou = _parse_number_field(r'首冲\s*[：:]', chunk)
        return (jie, shou) if jie is not None and shou is not None else None

    def _extract_strict(chunk):
        jie = _parse_number_field_strict(r'接电报\s*[：:]', chunk)
        shou = _parse_number_field_strict(r'首冲\s*[：:]', chunk)
        return (jie, shou) if jie is not None and shou is not None else None

    r = _extract_strict(slices['last'])
    if r:
        return r[0], r[1], 'last'
    for key in ['third', 'second', 'first']:
        r = _extract(slices[key])
        if r:
            return r[0], r[1], key
    return None


async def handle_deposit_report(update: Update, context: CallbackContext) -> None:
    msg = update.message
    if not msg:
        return
    text = msg.text or msg.caption or ''
    if '接电报' not in text or '首冲' not in text:
        return
    result = _parse_deposit_form(text)
    if not result:
        return
    jie, shou, section = result
    chat_id = str(update.effective_chat.id)
    today = get_data_key()
    reports = context.application.bot_data.setdefault(DEPOSIT_REPORT_KEY, {})
    chat_day = reports.setdefault(chat_id, {}).setdefault(today, [])
    _upsert_deposit_entry(chat_day, _make_deposit_entry(jie, shou, section, msg.message_id, msg.from_user.id if msg.from_user else None))
    if context.application.persistence:
        await context.application.persistence.flush()


async def handle_deposit_report_edit(update: Update, context: CallbackContext) -> None:
    msg = update.edited_message
    if not msg:
        return
    text = msg.text or msg.caption or ''
    if re.search(r"(?im)^\s*(?:Khaifa|Khat)\s*[-:]|^\s*Date\s*[-:]", text):
        phone_number, id_number = _extract_phone_id_values(text)
        _upsert_phone_id_report_entry(
            context.application.bot_data,
            str(update.effective_chat.id),
            get_data_key(),
            msg.message_id,
            phone_number,
            id_number,
        )
    if '接电报' not in text or '首冲' not in text:
        if context.application.persistence:
            await context.application.persistence.flush()
        return
    user_id = msg.from_user.id if msg.from_user else None
    chat_id = str(update.effective_chat.id)
    today = get_data_key()
    reports = context.application.bot_data.setdefault(DEPOSIT_REPORT_KEY, {})
    day_list = reports.setdefault(chat_id, {}).setdefault(today, [])
    result = _parse_deposit_form(text)

    def _fmt(v): return int(v) if v == int(v) else v
    key_fn = (lambda e: e.get('user_id') == user_id) if user_id else (lambda e: e.get('msg_id') == msg.message_id)
    updated = False
    for i, entry in enumerate(day_list):
        if key_fn(entry):
            if result:
                day_list[i] = _make_deposit_entry(result[0], result[1], result[2], msg.message_id, user_id)
                updated = True
            else:
                day_list.pop(i)
            break
    else:
        if result:
            _upsert_deposit_entry(day_list, _make_deposit_entry(result[0], result[1], result[2], msg.message_id, user_id))
            updated = True

    if context.application.persistence:
        await context.application.persistence.flush()
    if updated and result:
        jie, shou, section = result
        pct = round(shou * 100 / jie, 2) if jie > 0 else 0
        await msg.reply_text(f"✅ Edit [{section}]\n接电报：{_fmt(jie)}   首冲：{_fmt(shou)}   ({pct}%)")


async def deposit_total_command(update: Update, context: CallbackContext) -> None:
    await save_chat_id(update.effective_chat.id, context, update.effective_chat.type)
    chat_id = str(update.effective_chat.id)
    today = get_data_key()
    day_list = context.application.bot_data.get(DEPOSIT_REPORT_KEY, {}).get(chat_id, {}).get(today, [])
    valid = [r for r in day_list if r.get('parser_version') == 2 and r.get('section') in {'first', 'second', 'third', 'last'}]

    if not valid:
        await update.message.reply_text("📊 ယနေ့ deposit report မရှိသေးပါ။")
        return

    def _fmt(v): return int(v) if v == int(v) else v
    total_jie = sum(r['jie'] for r in valid)
    total_shou = sum(r['shou'] for r in valid)
    pct_str = f"{round(total_shou * 100 / total_jie, 2)}%" if total_jie > 0 else "N/A"

    await update.message.reply_text(
        f"📊 <b>Deposit Total</b>  ({today})\n\n"
        f"接电报：<b>{_fmt(total_jie)}</b>\n首冲：<b>{_fmt(total_shou)}</b>\n百分之：<b>{pct_str}</b>\n\n"
        f"<i>From {len(valid)} reports</i>",
        parse_mode='HTML'
    )
    context.application.bot_data.get(DEPOSIT_REPORT_KEY, {}).get(chat_id, {}).pop(today, None)
    if context.application.persistence:
        await context.application.persistence.flush()


def _make_whatsapp_entry(jinfen, zhuanhua, register, section, msg_id, user_id=None) -> dict:
    return {'jinfen': jinfen, 'zhuanhua': zhuanhua, 'register': register, 'section': section,
            'msg_id': msg_id, 'user_id': user_id, 'parser_version': 1}


def _parse_whatsapp_form(text: str):
    required = [r'👉\s*first', r'👉\s*second', r'👉\s*third', r'👉\s*last',
                r'进粉数量\s*[：:]', r'转化到电报\s*[：:]', r'register\s*[：:]']
    if not all(re.search(p, text, re.IGNORECASE) for p in required):
        return None

    first_m = re.search(r'👉\s*first', text, re.IGNORECASE)
    second_m = re.search(r'👉\s*second', text, re.IGNORECASE)
    third_m = re.search(r'👉\s*third', text, re.IGNORECASE)
    last_m = re.search(r'👉\s*last', text, re.IGNORECASE)
    if not (first_m and second_m and third_m and last_m):
        return None

    slices = {
        'first': text[first_m.start():second_m.start()],
        'second': text[second_m.start():third_m.start()],
        'third': text[third_m.start():last_m.start()],
        'last': text[last_m.start():],
    }

    def _extract(chunk):
        jinfen = _parse_number_field(r'进粉数量\s*[：:]', chunk)
        zhuanhua = _parse_number_field(r'转化到电报\s*[：:]', chunk)
        register = _parse_number_field(r'register\s*[：:]', chunk)
        if jinfen is not None and zhuanhua is not None:
            return jinfen, zhuanhua, (register if register is not None else 0)
        return None

    for key in ['last', 'third', 'second', 'first']:
        r = _extract(slices[key])
        if r:
            return r[0], r[1], r[2], key
    return None


async def handle_whatsapp_report(update: Update, context: CallbackContext) -> None:
    msg = update.message
    if not msg:
        return
    text = msg.text or msg.caption or ''
    if '进粉数量' not in text or '转化到电报' not in text:
        return
    result = _parse_whatsapp_form(text)
    if not result:
        return
    jinfen, zhuanhua, register, section = result
    chat_id = str(update.effective_chat.id)
    today = get_data_key()
    reports = context.application.bot_data.setdefault(WHATSAPP_REPORT_KEY, {})
    _upsert_deposit_entry(reports.setdefault(chat_id, {}).setdefault(today, []),
                          _make_whatsapp_entry(jinfen, zhuanhua, register, section, msg.message_id, msg.from_user.id if msg.from_user else None))
    if context.application.persistence:
        await context.application.persistence.flush()


async def handle_whatsapp_report_edit(update: Update, context: CallbackContext) -> None:
    msg = update.edited_message
    if not msg:
        return
    text = msg.text or msg.caption or ''
    if '进粉数量' not in text or '转化到电报' not in text:
        return
    user_id = msg.from_user.id if msg.from_user else None
    chat_id = str(update.effective_chat.id)
    today = get_data_key()
    reports = context.application.bot_data.setdefault(WHATSAPP_REPORT_KEY, {})
    day_list = reports.setdefault(chat_id, {}).setdefault(today, [])
    result = _parse_whatsapp_form(text)

    def _fmt(v): return int(v) if v == int(v) else v
    key_fn = (lambda e: e.get('user_id') == user_id) if user_id else (lambda e: e.get('msg_id') == msg.message_id)
    updated = False
    for i, entry in enumerate(day_list):
        if key_fn(entry):
            if result:
                day_list[i] = _make_whatsapp_entry(result[0], result[1], result[2], result[3], msg.message_id, user_id)
                updated = True
            else:
                day_list.pop(i)
            break
    else:
        if result:
            _upsert_deposit_entry(day_list, _make_whatsapp_entry(result[0], result[1], result[2], result[3], msg.message_id, user_id))
            updated = True

    if context.application.persistence:
        await context.application.persistence.flush()
    if updated and result:
        jinfen, zhuanhua, register, section = result
        pct = round(zhuanhua * 100 / jinfen, 2) if jinfen > 0 else 0
        await msg.reply_text(f"✅ Edit [{section}]\n进粉数量：{_fmt(jinfen)}   转化到电报：{_fmt(zhuanhua)}   register：{_fmt(register)}   ({pct}%)")


async def whatsapp_total_command(update: Update, context: CallbackContext) -> None:
    await save_chat_id(update.effective_chat.id, context, update.effective_chat.type)
    chat_id = str(update.effective_chat.id)
    today = get_data_key()
    day_list = context.application.bot_data.get(WHATSAPP_REPORT_KEY, {}).get(chat_id, {}).get(today, [])
    valid = [r for r in day_list if r.get('parser_version') == 1 and r.get('section') in {'first', 'second', 'third', 'last'}]

    if not valid:
        await update.message.reply_text("📊 ယနေ့ WhatsApp report မရှိသေးပါ။")
        return

    def _fmt(v): return int(v) if v == int(v) else v
    total_jinfen = sum(r['jinfen'] for r in valid)
    total_zhuanhua = sum(r['zhuanhua'] for r in valid)
    total_register = sum(r.get('register', 0) for r in valid)
    pct_str = f"{round(total_zhuanhua * 100 / total_jinfen, 2)}%" if total_jinfen > 0 else "N/A"

    await update.message.reply_text(
        f"📊 <b>WhatsApp Total</b>  ({today})\n\n"
        f"进粉数量：<b>{_fmt(total_jinfen)}</b>\n转化到电报：<b>{_fmt(total_zhuanhua)}</b>\n"
        f"register：<b>{_fmt(total_register)}</b>\n百分之：<b>{pct_str}</b>\n\n"
        f"<i>From {len(valid)} reports</i>",
        parse_mode='HTML'
    )
    context.application.bot_data.get(WHATSAPP_REPORT_KEY, {}).get(chat_id, {}).pop(today, None)
    if context.application.persistence:
        await context.application.persistence.flush()


# ============================================================
# SCHEDULE
# ============================================================

def _is_group_chat(chat) -> bool:
    return bool(chat and chat.type in {"group", "supergroup"})


def _schedule_belongs_to_group(schedule: dict, group_id: int) -> bool:
    return any(str(value) == str(group_id) for value in schedule.get("group_ids", []))


async def _is_group_schedule_admin(
    context: CallbackContext, user_id: int, group_id: int
) -> bool:
    """Check current Telegram owner/admin membership in the originating group."""
    try:
        admins = await context.bot.get_chat_administrators(chat_id=int(group_id))
        return any(admin.user.id == int(user_id) for admin in admins)
    except Exception as exc:
        logging.warning(
            "Could not verify group admins for schedule action by user %s in group %s: %s",
            user_id, group_id, exc
        )
        return False


async def _require_group_schedule_admin(
    update: Update, context: CallbackContext
) -> bool:
    """Verify owner/admin rights for the group that owns this schedule session."""
    chat = update.effective_chat
    user = update.effective_user
    message = _update_message(update)
    bot_data = context.application.bot_data

    if _is_group_chat(chat):
        group_id = chat.id
    elif chat and chat.type == "private":
        group_id = context.user_data.get("schedule_pm_group_id")
        if group_id is None:
            if message:
                await _reply_custom(message, bot_data, "schedule_group_only")
            return False
    else:
        if message:
            await _reply_custom(message, bot_data, "schedule_group_only")
        return False

    if not user:
        if message:
            await _reply_custom(message, bot_data, "schedule_admin_only")
        return False

    allowed = await _is_group_schedule_admin(context, user.id, int(group_id))
    if not allowed and message:
        await _reply_custom(message, bot_data, "schedule_admin_only")
    return allowed


_SCHEDULE_PM_TOKEN_TTL_SECONDS = 300
_SCHEDULE_PM_TOKENS: dict[str, dict] = {}


def _create_schedule_pm_token(user_id: int, group_id: int, action: str) -> str:
    """Create a short-lived, one-use, user/group/action-bound private-chat token."""
    if action not in {"set", "remove"}:
        raise ValueError("Unsupported schedule PM action")
    now = datetime.now(pytz.UTC).timestamp()
    for old_token, payload in list(_SCHEDULE_PM_TOKENS.items()):
        if float(payload.get("expires_at", 0)) <= now:
            _SCHEDULE_PM_TOKENS.pop(old_token, None)

    token = secrets.token_urlsafe(18)
    while token in _SCHEDULE_PM_TOKENS:
        token = secrets.token_urlsafe(18)
    _SCHEDULE_PM_TOKENS[token] = {
        "user_id": int(user_id),
        "group_id": int(group_id),
        "action": action,
        "expires_at": now + _SCHEDULE_PM_TOKEN_TTL_SECONDS,
    }
    return f"sched_{token}"


def _consume_schedule_pm_token(parameter: str, user_id: int) -> dict | None:
    """Consume a valid token exactly once and only for the user who requested it."""
    match = re.fullmatch(r"sched_([A-Za-z0-9_-]{20,40})", parameter or "")
    if not match:
        return None
    token = match.group(1)
    payload = _SCHEDULE_PM_TOKENS.get(token)
    if not payload:
        return None
    if float(payload.get("expires_at", 0)) <= datetime.now(pytz.UTC).timestamp():
        _SCHEDULE_PM_TOKENS.pop(token, None)
        return None
    if str(payload.get("user_id")) != str(user_id):
        return None
    _SCHEDULE_PM_TOKENS.pop(token, None)
    return dict(payload)


async def _schedule_pm_deep_link(context: CallbackContext, parameter: str) -> str:
    username = getattr(context.bot, "username", None)
    if not username:
        username = (await context.bot.get_me()).username
    if not username:
        raise RuntimeError("Telegram bot username is unavailable")
    return f"https://t.me/{username}?start={parameter}"


def _clear_schedule_pm_session(context: CallbackContext) -> None:
    for key in (
        "schedule_pm_group_id", "schedule_pm_action",
        "new_schedule_group_id", "new_schedule_hour", "new_schedule_minute",
        "new_schedule_message", "new_schedule_type",
        "new_schedule_media_type", "new_schedule_file_id",
    ):
        context.user_data.pop(key, None)


async def _send_schedule_pm_link(
    message, context: CallbackContext, group_id: int, action: str
) -> None:
    bot_data = context.application.bot_data
    try:
        parameter = _create_schedule_pm_token(message.from_user.id, group_id, action)
        url = await _schedule_pm_deep_link(context, parameter)
    except Exception:
        logging.exception(
            "Could not create schedule PM link for user %s, group %s",
            getattr(getattr(message, "from_user", None), "id", None), group_id
        )
        await _reply_custom(message, bot_data, "schedule_pm_link_invalid")
        return
    await _reply_custom(
        message,
        bot_data,
        "schedule_open_pm_prompt",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("Open Bot PM", url=url, style="primary")
        ]]),
    )


async def schedule_management_menu(
    update: Update, context: CallbackContext
) -> None:
    """Show the group-scoped private-management choices under the requested text."""
    message = _update_message(update)
    chat = update.effective_chat
    if not message or not _is_group_chat(chat):
        if message:
            await _reply_custom(
                message, context.application.bot_data, "schedule_group_only"
            )
        return

    bot_data = context.application.bot_data
    keyboard = InlineKeyboardMarkup([[
        _schedule_keyboard_button(
            bot_data,
            "schedule_set_button",
            callback_data="schedule_pm_open_set",
            style="primary",
        ),
        _schedule_keyboard_button(
            bot_data,
            "schedule_remove_button",
            callback_data="schedule_pm_open_remove",
            style="danger",
        ),
    ]])
    await _reply_custom(
        message, bot_data, "schedule_management_message",
        reply_markup=keyboard,
    )


async def schedule_pm_open_callback(
    update: Update, context: CallbackContext
) -> None:
    query = update.callback_query
    chat = update.effective_chat
    user = update.effective_user
    bot_data = context.application.bot_data
    if not query:
        return
    if not _is_group_chat(chat) or not user:
        await query.answer(
            "Open Schedule Management from its original group.", show_alert=True
        )
        return
    if not await _is_group_schedule_admin(context, user.id, chat.id):
        await query.answer(
            get_msg(bot_data, "schedule_admin_only"), show_alert=True
        )
        return

    action = {
        "schedule_pm_open_set": "set",
        "schedule_pm_open_remove": "remove",
    }.get(query.data)
    if not action:
        await query.answer("This schedule action is no longer available.", show_alert=True)
        return

    parameter = _create_schedule_pm_token(user.id, chat.id, action)
    try:
        url = await _schedule_pm_deep_link(context, parameter)
        await query.answer(url=url)
    except Exception:
        logging.exception(
            "Could not open schedule PM for user %s, group %s", user.id, chat.id
        )
        try:
            await query.answer(
                "Please open the bot in private chat using the link below.",
                show_alert=True,
            )
        except Exception:
            pass
        try:
            await _reply_custom(
                query.message,
                bot_data,
                "schedule_open_pm_prompt",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton(
                        "Open Bot PM", url=await _schedule_pm_deep_link(context, parameter),
                        style="primary",
                    )
                ]]),
            )
        except Exception:
            logging.exception("Could not send schedule PM fallback link")


def _schedule_type_label(bot_data: dict, schedule: dict) -> str:
    key = "schedule_type_once_label" if schedule.get("type") == "once" else "schedule_type_daily_label"
    return get_msg(bot_data, key)


def _schedule_picker_label(
    bot_data: dict, sched_id: str, schedule: dict
) -> str:
    """Build a unique schedule button label, leaving custom emoji for its native icon."""
    schedule_time = f"{int(schedule.get('hour', 0)):02d}:{int(schedule.get('minute', 0)):02d}"
    stored = _get_custom_msgs(bot_data).get("schedule_list_item", {})
    template = stored.get("text") or DEFAULT_MSGS.get("schedule_list_item", "")
    emoji_entity, custom_emoji_id = _first_custom_emoji_entity(
        stored.get("entities") or []
    )
    # Inline button labels cannot carry MessageEntity metadata. Remove the first
    # custom-emoji glyph from the template and render it via icon_custom_emoji_id.
    # Removing it before placeholder substitution keeps its UTF-16 offset valid.
    if emoji_entity and custom_emoji_id:
        template = _remove_entity_from_text(template, emoji_entity)
    rendered = _safe_substitute(
        template,
        time=schedule_time,
        type=_schedule_type_label(bot_data, schedule),
        id=sched_id,
        message=str(schedule.get("message", ""))[:40],
    )
    rendered = " ".join(str(rendered or "").split()).strip()
    # Always reserve space for the ID so duplicate/custom labels remain unique.
    prefix = rendered.replace(str(sched_id), "", 1).strip(" •|·-")
    suffix = f" · {sched_id}"
    prefix = prefix[:max(0, 64 - len(suffix))]
    return f"{prefix}{suffix}" if prefix else str(sched_id)[:64]


def _schedule_picker_button(
    bot_data: dict, sched_id: str, schedule: dict
) -> InlineKeyboardButton:
    """Build a schedule picker button with its template's animated emoji icon."""
    kwargs = {"callback_data": f"sched_remove_pick_{sched_id}"}
    custom_emoji_id = _get_first_custom_emoji_id(bot_data, "schedule_list_item")
    if custom_emoji_id:
        kwargs["icon_custom_emoji_id"] = custom_emoji_id
    return InlineKeyboardButton(
        _schedule_picker_label(bot_data, sched_id, schedule),
        **kwargs,
    )


async def scheduled_message_job(context: CallbackContext) -> None:
    sched_id = context.job.data.get("sched_id")
    schedules = context.application.bot_data.get("schedules", {})
    sched = schedules.get(sched_id)
    if not sched:
        return

    for group_id in sched.get("group_ids", []):
        try:
            if sched.get("media_type") == "sticker" and sched.get("file_id"):
                # Telegram uses send_sticker for static, animated and video stickers.
                await context.application.bot.send_sticker(
                    chat_id=int(group_id), sticker=sched["file_id"]
                )
            else:
                # Keep existing text schedules fully backward compatible.
                await context.application.bot.send_message(
                    chat_id=int(group_id), text=sched["message"]
                )
        except Exception as exc:
            logging.warning("Scheduled message failed for %s: %s", group_id, exc)

    if sched.get("type") == "once":
        mongo_result = delete_schedule_from_mongo(sched_id)
        if mongo_result is False:
            logging.error("One-time schedule %s could not be deleted from MongoDB", sched_id)
        schedules.pop(sched_id, None)
        if context.application.persistence:
            await context.application.persistence.flush()


async def setschedule_command(update: Update, context: CallbackContext) -> int:
    """Legacy group command redirects schedule creation to a bound PM session."""
    chat = update.effective_chat
    message = _update_message(update)
    if not _is_group_chat(chat):
        if message:
            await _reply_custom(message, context.application.bot_data, "schedule_group_only")
        return ConversationHandler.END
    if not await _require_group_schedule_admin(update, context):
        return ConversationHandler.END
    if message:
        await _send_schedule_pm_link(message, context, chat.id, "set")
    return ConversationHandler.END


async def schedule_start_entry(
    update: Update, context: CallbackContext
) -> int:
    """Conversation entry point for normal /start and signed schedule PM links."""
    chat = update.effective_chat
    message = _update_message(update)
    bot_data = context.application.bot_data
    parameter = context.args[0] if context.args else ""
    logging.info(
        "Schedule PM entry received: user_id=%s chat_type=%s schedule_link=%s",
        update.effective_user.id if update.effective_user else None,
        chat.type if chat else None,
        parameter.startswith("sched_"),
    )

    if not chat or chat.type != "private" or not parameter.startswith("sched_"):
        if chat and chat.type == "private":
            _clear_schedule_pm_session(context)
        await start(update, context)
        return ConversationHandler.END

    user = update.effective_user
    payload = _consume_schedule_pm_token(parameter, user.id) if user else None
    if not payload:
        if message:
            await _reply_custom(message, bot_data, "schedule_pm_link_invalid")
        return ConversationHandler.END

    _clear_schedule_pm_session(context)
    group_id = int(payload["group_id"])
    logging.info(
        "Schedule PM session accepted: user_id=%s group_id=%s action=%s",
        user.id if user else None,
        group_id,
        payload.get("action"),
    )
    context.user_data["schedule_pm_group_id"] = group_id
    context.user_data["schedule_pm_action"] = payload["action"]
    if not await _require_group_schedule_admin(update, context):
        _clear_schedule_pm_session(context)
        return ConversationHandler.END

    if payload["action"] == "set":
        for key in (
            "new_schedule_hour", "new_schedule_minute",
            "new_schedule_message", "new_schedule_type",
            "new_schedule_media_type", "new_schedule_file_id",
        ):
            context.user_data.pop(key, None)
        context.user_data["new_schedule_group_id"] = group_id
        await _reply_custom(message, bot_data, "schedule_time_prompt")
        return SCHEDULE_SET_TIME

    if payload["action"] == "remove":
        await _show_group_schedule_picker(update, context, group_id=group_id)
        return ConversationHandler.END

    _clear_schedule_pm_session(context)
    if message:
        await _reply_custom(message, bot_data, "schedule_pm_link_invalid")
    return ConversationHandler.END


async def schedule_set_time(update: Update, context: CallbackContext) -> int:
    message = update.effective_message
    logging.info(
        "Schedule PM time-state handler invoked: user_id=%s chat_type=%s has_text=%s",
        update.effective_user.id if update.effective_user else None,
        update.effective_chat.type if update.effective_chat else None,
        bool(message and message.text),
    )
    text = (message.text or "").strip() if message else ""
    match = re.match(r"^(\d{1,2}):(\d{2})$", text)
    bot_data = context.application.bot_data
    if not match:
        await _reply_custom(message, bot_data, "schedule_invalid_time")
        return SCHEDULE_SET_TIME

    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        await _reply_custom(message, bot_data, "schedule_invalid_time_value")
        return SCHEDULE_SET_TIME

    context.user_data["new_schedule_hour"] = hour
    context.user_data["new_schedule_minute"] = minute
    await _reply_custom(
        message, bot_data, "schedule_message_prompt", time=f"{hour:02d}:{minute:02d}"
    )
    return SCHEDULE_SET_MESSAGE


async def schedule_set_message(update: Update, context: CallbackContext) -> int:
    message = update.effective_message
    if message and message.sticker:
        # Telegram stickers have no caption field. Store the file_id separately
        # and keep a readable placeholder for the existing schedule overview UI.
        context.user_data["new_schedule_message"] = "[Sticker]"
        context.user_data["new_schedule_media_type"] = "sticker"
        context.user_data["new_schedule_file_id"] = message.sticker.file_id
    elif message and message.text and message.text.strip():
        context.user_data["new_schedule_message"] = message.text
        context.user_data.pop("new_schedule_media_type", None)
        context.user_data.pop("new_schedule_file_id", None)
    else:
        await _reply_custom(message, context.application.bot_data, "schedule_message_prompt",
                            time=f"{int(context.user_data['new_schedule_hour']):02d}:{int(context.user_data['new_schedule_minute']):02d}")
        return SCHEDULE_SET_MESSAGE
    bot_data = context.application.bot_data
    keyboard = InlineKeyboardMarkup([
        [_schedule_keyboard_button(
            bot_data,
            "schedule_once_button",
            callback_data="sched_type_once",
            style="primary",
        )],
        [_schedule_keyboard_button(
            bot_data,
            "schedule_daily_button",
            callback_data="sched_type_daily",
            style="primary",
        )],
        [_schedule_keyboard_button(
            bot_data,
            "schedule_cancel_button",
            callback_data="sched_cancel",
            style="danger",
        )],
    ])
    await _reply_custom(
        message, bot_data, "schedule_type_prompt",
        reply_markup=keyboard,
        time=f"{int(context.user_data['new_schedule_hour']):02d}:{int(context.user_data['new_schedule_minute']):02d}",
    )
    return SCHEDULE_SELECT_TYPE


async def schedule_select_type(update: Update, context: CallbackContext) -> int:
    query = update.callback_query
    await query.answer()
    bot_data = context.application.bot_data

    if query.data == "sched_cancel":
        await _edit_custom(query, bot_data, "schedule_cancelled")
        _clear_schedule_pm_session(context)
        return ConversationHandler.END

    if query.data not in {"sched_type_once", "sched_type_daily"}:
        await _edit_custom(query, bot_data, "schedule_missing_data")
        _clear_schedule_pm_session(context)
        return ConversationHandler.END

    if (
        context.user_data.get("schedule_pm_action") != "set"
        or not await _require_group_schedule_admin(update, context)
    ):
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
        _clear_schedule_pm_session(context)
        return ConversationHandler.END

    group_id = context.user_data.get("new_schedule_group_id")
    pm_group_id = context.user_data.get("schedule_pm_group_id")
    if (
        not update.effective_chat
        or update.effective_chat.type != "private"
        or pm_group_id is None
        or str(group_id) != str(pm_group_id)
    ):
        await _edit_custom(query, bot_data, "schedule_missing_data")
        _clear_schedule_pm_session(context)
        return ConversationHandler.END

    hour = context.user_data.pop("new_schedule_hour", None)
    minute = context.user_data.pop("new_schedule_minute", None)
    message_text = context.user_data.pop("new_schedule_message", None)
    media_type = context.user_data.pop("new_schedule_media_type", None)
    file_id = context.user_data.pop("new_schedule_file_id", None)
    has_content = bool(message_text) or (media_type == "sticker" and bool(file_id))
    if hour is None or minute is None or not has_content:
        await _edit_custom(query, bot_data, "schedule_missing_data")
        _clear_schedule_pm_session(context)
        return ConversationHandler.END

    schedule_type = "once" if query.data == "sched_type_once" else "daily"
    from datetime import datetime as _dt, timedelta as _td
    import uuid

    schedules = context.application.bot_data.setdefault("schedules", {})
    sched_id = str(uuid.uuid4())[:8]
    while sched_id in schedules:
        sched_id = str(uuid.uuid4())[:8]
    schedule = {
        "hour": int(hour),
        "minute": int(minute),
        "message": str(message_text or "[Sticker]"),
        "group_ids": [int(group_id)],
        "type": schedule_type,
    }
    if media_type == "sticker" and file_id:
        schedule["media_type"] = "sticker"
        schedule["file_id"] = str(file_id)
    schedules[sched_id] = schedule

    try:
        tz = get_yangon_tz()
        if schedule_type == "once":
            now = _dt.now(tz)
            target_dt = now.replace(
                hour=int(hour), minute=int(minute), second=0, microsecond=0
            )
            if target_dt <= now:
                target_dt += _td(days=1)
            context.application.job_queue.run_once(
                scheduled_message_job,
                when=target_dt,
                name=sched_id,
                data={"sched_id": sched_id},
            )
            fire_label = get_msg(
                bot_data,
                "schedule_once_fire_label",
                datetime=target_dt.strftime("%Y-%m-%d %H:%M"),
            )
        else:
            context.application.job_queue.run_daily(
                scheduled_message_job,
                time=time(hour=int(hour), minute=int(minute), tzinfo=tz),
                name=sched_id,
                data={"sched_id": sched_id},
            )
            fire_label = get_msg(
                bot_data,
                "schedule_daily_fire_label",
                time=f"{int(hour):02d}:{int(minute):02d}",
            )
    except Exception as exc:
        logging.exception("Could not schedule job %s: %s", sched_id, exc)
        schedules.pop(sched_id, None)
        await _edit_custom(query, bot_data, "schedule_create_failed")
        _clear_schedule_pm_session(context)
        return ConversationHandler.END

    mongo_result = save_schedule_to_mongo(sched_id, schedule)
    if mongo_result is not True:
        schedules.pop(sched_id, None)
        for job in context.application.job_queue.get_jobs_by_name(sched_id):
            job.schedule_removal()
        if mongo_result is False:
            cleanup_result = delete_schedule_from_mongo(sched_id)
            if cleanup_result is False:
                logging.error(
                    "Could not roll back schedule %s after MongoDB save failure",
                    sched_id,
                )
        if context.application.persistence:
            await context.application.persistence.flush()
        await _edit_custom(query, bot_data, "schedule_save_failed")
        _clear_schedule_pm_session(context)
        return ConversationHandler.END

    if context.application.persistence:
        await context.application.persistence.flush()

    try:
        originating_group = await context.bot.get_chat(chat_id=int(group_id))
        group_name = originating_group.title or str(group_id)
    except Exception:
        group_name = str(group_id)
    if len(message_text) > 60:
        message_preview = message_text[:57] + "..."
    else:
        message_preview = message_text

    await _edit_custom(
        query,
        bot_data,
        "schedule_saved",
        fire_label=fire_label,
        message=message_preview,
        group_name=group_name,
        schedule_id=sched_id,
    )
    _clear_schedule_pm_session(context)
    return ConversationHandler.END


async def schedule_cancel(update: Update, context: CallbackContext) -> int:
    bot_data = context.application.bot_data
    message = _update_message(update)
    if update.callback_query:
        await update.callback_query.answer()
        await _edit_custom(update.callback_query, bot_data, "schedule_cancelled")
    elif message:
        await _reply_custom(message, bot_data, "schedule_cancelled")
    _clear_schedule_pm_session(context)
    return ConversationHandler.END


async def _show_group_schedule_picker(
    update: Update,
    context: CallbackContext,
    schedule_id_filter: str | None = None,
    group_id: int | None = None,
) -> None:
    message = _update_message(update)
    chat = update.effective_chat
    bot_data = context.application.bot_data
    if group_id is None:
        if chat and chat.type == "private":
            group_id = context.user_data.get("schedule_pm_group_id")
        elif _is_group_chat(chat):
            group_id = chat.id
    if not message or group_id is None:
        if message:
            await _reply_custom(message, bot_data, "schedule_group_only")
        return

    group_id = int(group_id)
    schedules = bot_data.get("schedules", {})
    group_schedules = [
        (str(sched_id), sched)
        for sched_id, sched in schedules.items()
        if _schedule_belongs_to_group(sched, group_id)
        and (schedule_id_filter is None or str(sched_id) == str(schedule_id_filter))
    ]

    if not group_schedules:
        await _reply_custom(message, bot_data, "schedule_remove_none")
        if chat and chat.type == "private":
            _clear_schedule_pm_session(context)
        return

    keyboard = []
    for sched_id, sched in sorted(
        group_schedules,
        key=lambda item: (
            int(item[1].get("hour", 0)), int(item[1].get("minute", 0)), item[0]
        ),
    ):
        keyboard.append([
            _schedule_picker_button(bot_data, sched_id, sched)
        ])
    keyboard.append([_schedule_keyboard_button(
        bot_data,
        "schedule_remove_cancel_button",
        callback_data="sched_remove_cancel",
        style="primary",
    )])
    await _reply_custom(
        message, bot_data, "schedule_remove_prompt",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def removeschedule_command(update: Update, context: CallbackContext) -> None:
    """Legacy group command redirects schedule removal to a bound PM session."""
    chat = update.effective_chat
    message = _update_message(update)
    if not _is_group_chat(chat):
        if message:
            await _reply_custom(message, context.application.bot_data, "schedule_group_only")
        return
    if not await _require_group_schedule_admin(update, context):
        return
    if message:
        await _send_schedule_pm_link(message, context, chat.id, "remove")


async def schedule_remove_text_handler(
    update: Update, context: CallbackContext
) -> None:
    message = update.effective_message
    if not message or not message.text:
        return
    if not await _require_group_schedule_admin(update, context):
        return

    text = message.text.strip()
    bot_data = context.application.bot_data
    if text in _schedule_keyboard_labels(bot_data, "schedule_remove_button"):
        context.chat_data.pop("schedule_remove_menu", None)
        await _show_group_schedule_picker(update, context)
        return

    menu = context.chat_data.get("schedule_remove_menu", {})
    if str(menu.get("chat_id")) != str(update.effective_chat.id):
        return

    if text == menu.get("cancel_label"):
        context.chat_data.pop("schedule_remove_menu", None)
        await _reply_custom(
            message,
            bot_data,
            "schedule_remove_cancelled",
            reply_markup=_main_reply_keyboard(bot_data, include_schedule=True),
        )
        return

    sched_id = menu.get("options", {}).get(text)
    if not sched_id:
        return

    schedule = bot_data.get("schedules", {}).get(sched_id)
    if not schedule or not _schedule_belongs_to_group(schedule, update.effective_chat.id):
        context.chat_data.pop("schedule_remove_menu", None)
        await _reply_custom(
            message,
            bot_data,
            "schedule_not_found",
            reply_markup=_main_reply_keyboard(bot_data, include_schedule=True),
        )
        return

    schedule_time = f"{int(schedule.get('hour', 0)):02d}:{int(schedule.get('minute', 0)):02d}"
    confirm_keyboard = InlineKeyboardMarkup([
        [_schedule_keyboard_button(
            bot_data,
            "schedule_delete_button",
            callback_data=f"sched_remove_delete_{sched_id}",
            style="danger",
        )],
        [_schedule_keyboard_button(
            bot_data,
            "schedule_delete_cancel_button",
            callback_data="sched_remove_cancel",
            style="primary",
        )],
    ])
    await _reply_custom(
        message,
        bot_data,
        "schedule_remove_confirm",
        reply_markup=confirm_keyboard,
        time=schedule_time,
        type=_schedule_type_label(bot_data, schedule),
        message=str(schedule.get("message", ""))[:300],
        id=sched_id,
    )


async def schedule_remove_callback(update: Update, context: CallbackContext) -> None:
    query = update.callback_query
    if not query:
        return
    bot_data = context.application.bot_data
    data = query.data or ""
    chat = update.effective_chat
    user = update.effective_user

    # Old group confirmations must not perform any change in the group anymore.
    # Redirect legacy Delete buttons into a fresh user/group-bound PM session.
    if _is_group_chat(chat):
        if data == "sched_remove_cancel":
            await query.answer()
            await _edit_custom(query, bot_data, "schedule_remove_cancelled")
            return
        if not user or not await _is_group_schedule_admin(context, user.id, chat.id):
            await query.answer(
                get_msg(bot_data, "schedule_admin_only"), show_alert=True
            )
            return
        parameter = _create_schedule_pm_token(user.id, chat.id, "remove")
        try:
            url = await _schedule_pm_deep_link(context, parameter)
            await query.answer(url=url)
        except Exception:
            logging.exception(
                "Could not redirect legacy group schedule action to PM: user=%s group=%s",
                user.id, chat.id,
            )
            try:
                await query.answer(
                    "Please open the bot in private chat using the link below.",
                    show_alert=True,
                )
            except Exception:
                pass
            try:
                await _reply_custom(
                    query.message,
                    bot_data,
                    "schedule_open_pm_prompt",
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton(
                            "Open Bot PM",
                            url=await _schedule_pm_deep_link(context, parameter),
                            style="primary",
                        )
                    ]]),
                )
            except Exception:
                logging.exception("Could not send legacy schedule PM fallback link")
        return

    await query.answer()
    if not chat or chat.type != "private":
        return
    group_id = context.user_data.get("schedule_pm_group_id")
    if (
        group_id is None
        or context.user_data.get("schedule_pm_action") != "remove"
        or not await _require_group_schedule_admin(update, context)
    ):
        _clear_schedule_pm_session(context)
        return
    group_id = int(group_id)

    if data == "sched_remove_cancel":
        await _edit_custom(query, bot_data, "schedule_remove_cancelled")
        _clear_schedule_pm_session(context)
        return

    pick_match = re.fullmatch(r"sched_remove_pick_([A-Za-z0-9_-]+)", data)
    if pick_match:
        sched_id = pick_match.group(1)
        schedule = bot_data.get("schedules", {}).get(sched_id)
        if not schedule or not _schedule_belongs_to_group(schedule, group_id):
            await _edit_custom(query, bot_data, "schedule_not_found")
            _clear_schedule_pm_session(context)
            return
        schedule_time = f"{int(schedule.get('hour', 0)):02d}:{int(schedule.get('minute', 0)):02d}"
        confirm_keyboard = InlineKeyboardMarkup([
            [_schedule_keyboard_button(
                bot_data,
                "schedule_delete_button",
                callback_data=f"sched_remove_delete_{sched_id}",
                style="danger",
            )],
            [_schedule_keyboard_button(
                bot_data,
                "schedule_delete_cancel_button",
                callback_data="sched_remove_cancel",
                style="primary",
            )],
        ])
        await _edit_custom(
            query,
            bot_data,
            "schedule_remove_confirm",
            reply_markup=confirm_keyboard,
            time=schedule_time,
            type=_schedule_type_label(bot_data, schedule),
            message=str(schedule.get("message", ""))[:300],
            id=sched_id,
        )
        return

    delete_match = re.fullmatch(r"sched_remove_delete_([A-Za-z0-9_-]+)", data)
    if not delete_match:
        await _edit_custom(query, bot_data, "schedule_not_found")
        _clear_schedule_pm_session(context)
        return

    sched_id = delete_match.group(1)
    schedules = bot_data.get("schedules", {})
    schedule = schedules.get(sched_id)
    if not schedule or not _schedule_belongs_to_group(schedule, group_id):
        await _edit_custom(query, bot_data, "schedule_not_found")
        _clear_schedule_pm_session(context)
        return

    schedule_time = f"{int(schedule.get('hour', 0)):02d}:{int(schedule.get('minute', 0)):02d}"
    remaining_groups = [
        value for value in schedule.get("group_ids", [])
        if str(value) != str(group_id)
    ]

    # Detach only the originating group; preserve any legacy shared schedule.
    if remaining_groups:
        updated_schedule = dict(schedule)
        updated_schedule["group_ids"] = remaining_groups
        mongo_result = save_schedule_to_mongo(sched_id, updated_schedule)
        if mongo_result is not True:
            await _edit_custom(query, bot_data, "schedule_delete_failed")
            return
        schedule["group_ids"] = remaining_groups
    else:
        mongo_result = delete_schedule_from_mongo(sched_id)
        if mongo_result is not True:
            await _edit_custom(query, bot_data, "schedule_delete_failed")
            return
        schedules.pop(sched_id, None)
        for job in context.application.job_queue.get_jobs_by_name(sched_id):
            job.schedule_removal()

    if context.application.persistence:
        await context.application.persistence.flush()
    await _edit_custom(
        query, bot_data, "schedule_delete_success", id=sched_id, time=schedule_time
    )
    _clear_schedule_pm_session(context)

async def listschedules_command(update: Update, context: CallbackContext) -> None:
    if not await _require_group_schedule_admin(update, context):
        return

    bot_data = context.application.bot_data
    chat_id = update.effective_chat.id
    schedules = [
        (str(sched_id), schedule)
        for sched_id, schedule in bot_data.get("schedules", {}).items()
        if _schedule_belongs_to_group(schedule, chat_id)
    ]
    if not schedules:
        await _reply_custom(update.effective_message, bot_data, "schedule_remove_none")
        return

    rows = []
    for index, (sched_id, schedule) in enumerate(schedules, 1):
        schedule_type = _schedule_type_label(bot_data, schedule)
        schedule_time = f"{int(schedule.get('hour', 0)):02d}:{int(schedule.get('minute', 0)):02d}"
        preview = str(schedule.get("message", ""))[:50]
        if len(str(schedule.get("message", ""))) > 50:
            preview += "..."
        rows.append(get_msg(
            bot_data,
            "schedule_list_text_item",
            i=index,
            id=sched_id,
            type=schedule_type,
            time=schedule_time,
            group_count=len(schedule.get("group_ids", [])),
            message=preview,
        ))
    await _reply_custom(
        update.effective_message,
        bot_data,
        "schedule_lists_prompt",
        suffix="".join(rows),
    )


def _build_schedule_overview_lines(
    schedules: dict, tracked_group_ids=()
) -> list[str]:
    """Build a read-only global schedule report, grouped by Telegram chat ID."""
    records = []
    groups = {}

    try:
        tracked_ids = list(tracked_group_ids or [])
    except TypeError:
        tracked_ids = []

    for group_id in tracked_ids:
        if group_id is not None and str(group_id).strip():
            groups.setdefault(str(group_id), [])

    schedule_items = schedules.items() if isinstance(schedules, dict) else []
    for raw_schedule_id, schedule in sorted(
        schedule_items, key=lambda item: str(item[0])
    ):
        if not isinstance(schedule, dict):
            continue

        schedule_id = str(raw_schedule_id)[:64]
        try:
            hour = int(schedule.get("hour", 0))
            minute = int(schedule.get("minute", 0))
            schedule_time = (
                f"{hour:02d}:{minute:02d}"
                if 0 <= hour <= 23 and 0 <= minute <= 59
                else "??:??"
            )
        except (TypeError, ValueError):
            schedule_time = "??:??"

        schedule_type = "ONE-TIME" if schedule.get("type") == "once" else "DAILY"
        message = " ".join(str(schedule.get("message", "")).split())
        if not message:
            message = "(empty message)"
        elif len(message) > 80:
            message = message[:77] + "..."

        raw_group_ids = schedule.get("group_ids", [])
        if not isinstance(raw_group_ids, (list, tuple, set)):
            raw_group_ids = []
        group_ids = sorted({
            str(group_id)
            for group_id in raw_group_ids
            if group_id is not None and str(group_id).strip()
        })

        record = {
            "id": schedule_id,
            "time": schedule_time,
            "type": schedule_type,
            "message": message,
            "group_ids": group_ids,
        }
        records.append(record)
        for group_id in group_ids:
            groups.setdefault(group_id, []).append(record)

    daily_total = sum(record["type"] == "DAILY" for record in records)
    once_total = sum(record["type"] == "ONE-TIME" for record in records)
    assignment_total = sum(len(record["group_ids"]) for record in records)

    lines = [
        "📅 GLOBAL SCHEDULE OVERVIEW",
        (
            f"Unique schedules: {len(records)} | Daily: {daily_total} "
            f"| One-time: {once_total}"
        ),
        (
            f"Groups: {len(groups)} | Group schedule assignments: "
            f"{assignment_total}"
        ),
        "",
    ]

    for group_id in sorted(groups):
        group_records = sorted(
            groups[group_id],
            key=lambda record: (record["time"], record["id"]),
        )
        group_daily = sum(record["type"] == "DAILY" for record in group_records)
        group_once = sum(
            record["type"] == "ONE-TIME" for record in group_records
        )
        lines.append(
            f"GROUP {group_id} — {len(group_records)} total "
            f"(Daily {group_daily} | One-time {group_once})"
        )
        if not group_records:
            lines.append("  No schedules.")
        else:
            for record in group_records:
                lines.append(
                    f"  {record['time']} | {record['type']} | "
                    f"ID {record['id']} — {record['message']}"
                )
        lines.append("")

    unassigned = [record for record in records if not record["group_ids"]]
    if unassigned:
        lines.append(f"UNASSIGNED SCHEDULES — {len(unassigned)}")
        for record in sorted(
            unassigned, key=lambda item: (item["time"], item["id"])
        ):
            lines.append(
                f"  {record['time']} | {record['type']} | "
                f"ID {record['id']} — {record['message']}"
            )
    elif not records:
        lines.append("No schedule entries found.")

    return lines


def _chunk_schedule_overview(lines: list[str], max_chars: int = 3500) -> list[str]:
    """Split the report into Telegram-safe plain-text messages."""
    chunks = []
    current_lines = []
    current_length = 0

    for line in lines:
        line_length = len(line) + (1 if current_lines else 0)
        if current_lines and current_length + line_length > max_chars:
            chunks.append("\n".join(current_lines))
            current_lines = [line]
            current_length = len(line)
        else:
            current_lines.append(line)
            current_length += line_length

    if current_lines:
        chunks.append("\n".join(current_lines))
    return chunks or ["📅 GLOBAL SCHEDULE OVERVIEW\nNo schedule entries found."]


async def allschedules_command(update: Update, context: CallbackContext) -> None:
    """Show all persisted/in-memory schedules to configured admins in private chat."""
    user = update.effective_user
    chat = update.effective_chat
    message = update.effective_message

    if not user or user.id not in ADMIN_IDS:
        return
    if not chat or chat.type != "private" or not message:
        return

    bot_data = context.application.bot_data
    lines = _build_schedule_overview_lines(
        bot_data.get("schedules", {}),
        bot_data.get("groups", ()),
    )
    for chunk in _chunk_schedule_overview(lines):
        await message.reply_text(chunk)


def save_schedule_to_mongo(sched_id: str, sched: dict) -> bool | None:
    """Persist one schedule; return None when MongoDB is not configured."""
    db = get_mongo_db()
    if db is None:
        return None
    try:
        payload = {
            "_id": str(sched_id),
            "hour": int(sched["hour"]),
            "minute": int(sched["minute"]),
            "message": str(sched["message"]),
            "group_ids": list(sched.get("group_ids", [])),
            "type": sched.get("type", "daily"),
        }
        if sched.get("media_type") == "sticker" and sched.get("file_id"):
            payload["media_type"] = "sticker"
            payload["file_id"] = str(sched["file_id"])
        db["schedules"].replace_one(
            {"_id": str(sched_id)},
            payload,
            upsert=True,
        )
        return True
    except (PyMongoError, ValueError, TypeError) as e:
        logging.warning(f"MongoDB save_schedule error for {sched_id}: {e}")
        return False


def delete_schedule_from_mongo(sched_id: str) -> bool | None:
    """Delete one schedule; return None when MongoDB is not configured."""
    if not os.getenv("MONGO_URI"):
        return None
    db = get_mongo_db()
    if db is None:
        return False
    try:
        db["schedules"].delete_one({"_id": str(sched_id)})
        return True
    except PyMongoError as e:
        logging.warning(f"MongoDB delete_schedule error for {sched_id}: {e}")
        return False


def load_persistent_schedules(bot_data: dict) -> None:
    """Restore schedules from MongoDB and migrate legacy pickle schedules once."""
    db = get_mongo_db()
    if db is None:
        return

    try:
        documents = list(db["schedules"].find({}))
    except PyMongoError as e:
        logging.warning(f"MongoDB load_schedules error: {e}")
        return

    mongo_schedules = {}
    for document in documents:
        try:
            sched_id = str(document["_id"])
            mongo_schedules[sched_id] = {
                "hour": int(document["hour"]),
                "minute": int(document["minute"]),
                "message": str(document["message"]),
                "group_ids": list(document.get("group_ids", [])),
                "type": document.get("type", "daily"),
                "media_type": document.get("media_type"),
                "file_id": document.get("file_id"),
            }
        except (KeyError, TypeError, ValueError) as e:
            logging.warning(f"Skipping malformed MongoDB schedule: {e}")

    if mongo_schedules:
        bot_data["schedules"] = mongo_schedules
        logging.info(
            f"schedules: restored {len(mongo_schedules)} schedule(s) from MongoDB"
        )
        return

    # Migrate schedules created before MongoDB schedule persistence was added.
    local_schedules = bot_data.get("schedules", {})
    for sched_id, sched in local_schedules.items():
        if save_schedule_to_mongo(sched_id, sched) is True:
            logging.info(f"schedules: migrated legacy schedule {sched_id} to MongoDB")


def restore_schedules(application: Application) -> None:
    from datetime import datetime as _dt, timedelta as _td
    schedules = application.bot_data.get('schedules', {})
    tz = get_yangon_tz()
    for sched_id, sched in schedules.items():
        try:
            if not application.job_queue.get_jobs_by_name(sched_id):
                if sched.get('type') == 'once':
                    now = _dt.now(tz)
                    target_dt = now.replace(hour=sched['hour'], minute=sched['minute'], second=0, microsecond=0)
                    if target_dt <= now:
                        target_dt += _td(days=1)
                    application.job_queue.run_once(scheduled_message_job, when=target_dt, name=sched_id, data={'sched_id': sched_id})
                else:
                    application.job_queue.run_daily(
                        scheduled_message_job,
                        time=time(hour=sched['hour'], minute=sched['minute'], tzinfo=tz),
                        name=sched_id, data={'sched_id': sched_id}
                    )
        except Exception as e:
            logging.warning(f"restore schedule {sched_id} failed: {e}")


# ============================================================
# PLUS COUNTER
# ============================================================

async def handle_plus_reply(update: Update, context: CallbackContext) -> None:
    msg = update.message
    if not msg or not msg.reply_to_message:
        return
    original = msg.reply_to_message
    sender = original.from_user
    if not sender:
        return

    sender_id = sender.id
    chat_id = msg.chat.id
    msg_key = (chat_id, original.message_id)
    count_key = (chat_id, sender_id)

    if msg_key in plus_counted_msgs:
        await _set_plus_message_reaction(
            context.application.bot,
            chat_id,
            original.message_id,
            context.application.bot_data,
        )
        given_count = plus_counted_msgs[msg_key]["count"]
        await _reply_custom_animated(
            original, context.application.bot_data, "plus_already",
            animated_counts={"given_count": given_count},
        )
        return

    plus_names[sender_id] = sender.full_name or sender.username or str(sender_id)
    plus_counters[count_key] = plus_counters.get(count_key, 0) + 1
    count = plus_counters[count_key]
    plus_counted_msgs[msg_key] = {"count": count, "sender_id": sender_id}
    save_plus_data()
    await _set_plus_message_reaction(
        context.application.bot,
        chat_id,
        original.message_id,
        context.application.bot_data,
    )
    await _reply_custom_plus(original, context.application.bot_data, count)


async def handle_minus_reply(update: Update, context: CallbackContext) -> None:
    msg = update.message
    if not msg or not msg.reply_to_message:
        return
    original = msg.reply_to_message
    chat_id = msg.chat.id
    msg_key = (chat_id, original.message_id)

    if msg_key in data_msg_map:
        record = data_msg_map.pop(msg_key)
        entry = record["entry"]
        date_key = record["date_key"]
        cid_str = record["chat_id"]

        # Remove the corresponding Phone / ID pair from the separate Deposit Report.
        # Older map records predate source_message_id, so recover it from the bot
        # reply's Telegram reply_to_message field when Telegram provides it.
        source_message_id = record.get("source_message_id")
        if source_message_id is None:
            source_message = getattr(original, "reply_to_message", None)
            source_message_id = getattr(source_message, "message_id", None)
        if source_message_id is not None:
            _remove_phone_id_report_entry(
                context.application.bot_data,
                cid_str,
                date_key,
                source_message_id,
            )

        # Remove from MongoDB
        entries = mg_load_group_data(cid_str, date_key)
        if entry in entries:
            entries.remove(entry)
            mg_save_group_data(cid_str, date_key, entries)
        # Remove from pickle fallback
        group_data = context.application.bot_data.get('group_data', {})
        p_entries = group_data.get(cid_str, {}).get(date_key, [])
        if entry in p_entries:
            p_entries.remove(entry)
            group_data.setdefault(cid_str, {})[date_key] = p_entries
            if context.application.persistence:
                await context.application.persistence.flush()

        monthly_record_id = record.get("monthly_record_id")
        if monthly_record_id and not remove_monthly_total_record(
            get_mongo_db(), cid_str, monthly_record_id
        ):
            logging.error(
                "Monthly Total reversal failed for chat=%s monthly_record_id=%s",
                cid_str, monthly_record_id,
            )

        save_data_msg_map()
        await _reply_custom(original, context.application.bot_data,
                            "minus_del_entry", entry=entry)
        return

    if msg_key not in plus_counted_msgs:
        await _reply_custom(original, context.application.bot_data, "minus_not_data")
        return

    record = plus_counted_msgs.pop(msg_key)
    given_count = record["count"]
    sender_id = record["sender_id"]
    count_key = (chat_id, sender_id)
    if count_key in plus_counters and plus_counters[count_key] > 0:
        plus_counters[count_key] -= 1
    save_plus_data()
    await _remove_plus_message_reaction(
        context.application.bot,
        chat_id,
        original.message_id,
    )
    await _reply_custom_animated(
        original, context.application.bot_data, "minus_del_plus",
        animated_counts={"given_count": given_count},
    )


async def handle_daqiang_reply(update: Update, context: CallbackContext) -> None:
    """Reply to '打枪' or 'သာချန်း' with the Username field from the quoted message.

    Trigger : any REPLY message whose text is exactly '打枪' or 'သာချန်း'.
    Action  : extract 'Username - <value>' from the replied-to message and send
              a customisable reply (supports animated emoji, stored in MongoDB
              via the existing /setmsg → save_bot_config_to_mongo flow).
    """
    msg = update.message
    if not msg or not msg.reply_to_message:
        return

    original = msg.reply_to_message
    original_text = (original.text or original.caption or '').strip()
    if not original_text:
        return

    # Extract Gmail field (handles "Gmail - value", "gmail: value", "Gmail — value")
    username_match = re.search(
        r'[Gg]mail\s*[-–—：:]\s*(.+?)(?:\n|$)',
        original_text,
    )
    if not username_match:
        # No Gmail field in the quoted message — silently ignore
        return

    username_value = username_match.group(1).strip()
    if not username_value or username_value in ('-', '–', '—'):
        return

    # Build sender mention from the ORIGINAL message's author (report owner)
    original_sender = original.from_user
    if original_sender:
        sender_mention = f"@{original_sender.username}" if original_sender.username else (original_sender.full_name or "User")
    else:
        sender_mention = "User"

    await _reply_custom(
        msg,
        context.application.bot_data,
        "daqiang_reply",
        username_value=username_value,
        sender_mention=sender_mention,
    )


GREEN_ALERT_KEYWORD_PATTERN = re.compile(
    r"green|scam|\bkil{2,}\b|"
    r"\bsame\s+bank\b|"
    r"\btelegram\s+direct\b|"
    r"\btg\s+direct\b|"
    r"\bdirect\b|"
    r"\bsame\s+id\b",
    re.IGNORECASE,
)


def _is_green_data_submission(text: str) -> bool:
    """Return True when a group submission contains a supported report keyword and an ID/phone-like number.

    Supported keywords are matched case-insensitively:
      - green, scam, kill (including repeated trailing l characters)
      - same bank (also covers forms such as "same bank & kill...")
      - telegram direct, tg direct, or the standalone word direct
      - same id (also covers forms such as "same id & kill" and "same id kill")

    HTML-encoded spaces such as "telegram&#x20;direct" are normalized before
    matching. A submission must also contain at least one sequence of 8 or
    more consecutive digits, preserving the existing data-submission guard.
    """
    if not text:
        return False

    # Telegram/text exports may expose an HTML-encoded space instead of a
    # normal whitespace character. Normalize the common space entities.
    normalized_text = re.sub(
        r"(?:&#x0*20;|&#0*32;|&nbsp;)",
        " ",
        text,
        flags=re.IGNORECASE,
    )

    if not GREEN_ALERT_KEYWORD_PATTERN.search(normalized_text):
        return False

    # At least one run of 8+ digits anywhere in the message.
    if not re.search(r"\d{8,}", normalized_text):
        return False

    return True


async def handle_green_report(update: Update, context: CallbackContext) -> None:
    """Count supported report-keyword submissions per chat per day and alert after threshold.

    - Works with text-only messages AND photo/media with caption.
    - Only fires for data submissions (a supported keyword plus an 8+ digit number).
    - Counts in-memory only (resets on bot restart or the next calendar day).
    - Starts alerting from (GREEN_ALERT_THRESHOLD + 1)-th submission onward.
    - Custom message stored in MongoDB via /setmsg → 'green_alert'.
    - Placeholder: {count} = today's running total for this chat.
    """
    msg = update.message
    if not msg or not msg.chat:
        return
    # Group/supergroup only
    if msg.chat.type not in ('group', 'supergroup'):
        return

    # Accept text messages and any media with a caption (photo, document, etc.)
    text = (msg.text or msg.caption or '').strip()
    if not text:
        return

    if not _is_green_data_submission(text):
        return

    chat_id = str(msg.chat.id)
    today_key = get_data_key()
    key = (chat_id, today_key)
    green_counters[key] = green_counters.get(key, 0) + 1
    count = green_counters[key]

    if count > GREEN_ALERT_THRESHOLD:
        await _reply_custom_animated(
            msg,
            context.application.bot_data,
            "green_alert",
            animated_counts={"count": count},
        )


async def total_plus_command(update: Update, context: CallbackContext) -> None:
    message = _update_message(update)
    current_chat = update.effective_chat.id
    chat_entries = {uid: cnt for (cid, uid), cnt in plus_counters.items() if cid == current_chat}

    if not chat_entries:
        await _reply_custom(message, context.application.bot_data, "total_plus_empty")
        return

    grand_total = sum(chat_entries.values())
    await _send_total_plus(
        message, context.application.bot_data,
        chat_entries, grand_total, plus_names,
    )
    _u = update.effective_user
    _mention = f"@{_u.username}" if (_u and _u.username) else (_u.full_name if _u else "User")
    await _reply_custom(message, context.application.bot_data,
                        "total_plus_footer", parse_mode='HTML', mention=_mention)


async def monthly_total_command(update: Update, context: CallbackContext) -> None:
    bot_data = context.application.bot_data

    async def send_custom(target, key, reply_markup=None, **fmt):
        await _reply_custom(
            target, bot_data, key, reply_markup=reply_markup, **fmt
        )

    def get_text(key, **fmt):
        return get_msg(bot_data, key, **fmt)

    def button_factory(key, callback_data, style):
        return _schedule_keyboard_button(
            bot_data, key, callback_data=callback_data, style=style
        )

    await monthly_total_command_impl(
        update,
        context,
        get_db=get_mongo_db,
        get_text=get_text,
        send_custom=send_custom,
        button_factory=button_factory,
    )


async def monthly_total_clear_callback(update: Update, context: CallbackContext) -> None:
    bot_data = context.application.bot_data

    async def edit_custom(query, key, reply_markup=None, **fmt):
        await _edit_custom(
            query, bot_data, key, reply_markup=reply_markup, **fmt
        )

    def get_text(key, **fmt):
        return get_msg(bot_data, key, **fmt)

    def button_factory(key, callback_data, style):
        return _schedule_keyboard_button(
            bot_data, key, callback_data=callback_data, style=style
        )

    await monthly_total_clear_callback_impl(
        update,
        context,
        get_db=get_mongo_db,
        is_group_admin=_is_group_schedule_admin,
        get_text=get_text,
        edit_custom=edit_custom,
        button_factory=button_factory,
    )


MONTHLY_ALL_CLEAR_TTL_SECONDS = 600


async def monthly_all_clear_start(update: Update, context: CallbackContext) -> None:
    """Open a two-step ADMIN-only confirmation to clear every group's monthly totals."""
    user = update.effective_user
    chat = update.effective_chat
    message = _update_message(update)
    if message is None:
        return
    if chat is None or chat.type != "private" or user is None or user.id not in ADMIN_IDS:
        await message.reply_text(
            "🔒 Monthly All Clear Data ကို Bot PM ထဲမှ ADMIN_IDS များသာ အသုံးပြုနိုင်ပါသည်။"
        )
        return

    summary = monthly_total_all_summary(get_mongo_db())
    if summary is None:
        await message.reply_text(
            "❌ Monthly Total Database ကို ဖတ်၍မရပါ။ Data များကို မပြောင်းလဲထားပါ။"
        )
        return
    if not summary["groups"] and not summary["submissions"]:
        await message.reply_text("ℹ️ ရှင်းလင်းရန် Group Monthly Total Data မရှိသေးပါ။")
        return

    token = secrets.token_urlsafe(8)
    context.user_data["monthly_all_clear_pending"] = {
        "token": token,
        "user_id": int(user.id),
        "created_at": datetime.now().timestamp(),
    }
    keyboard = InlineKeyboardMarkup([[
        _confirmation_button(
            context.application.bot_data,
            "confirm_button",
            f"monthly_all_clear_confirm_{token}",
            "success",
        ),
        _confirmation_button(
            context.application.bot_data,
            "cancel_button",
            f"monthly_all_clear_cancel_{token}",
            "danger",
        ),
    ]])
    await message.reply_text(
        "⚠️ <b>Monthly All Clear Data အတည်ပြုခြင်း</b>\n\n"
        f"Group အားလုံး၏ Monthly Total Data များကို Database မှ ရှင်းလင်းပါမည်။\n"
        f"👥 သိမ်းဆည်းထားသော Group: <b>{summary['groups']}</b> ခု\n"
        f"📊 Monthly records: <b>{summary['submissions']}</b> ခု\n\n"
        "ဤလုပ်ဆောင်ချက်သည် Group အားလုံး၏ Monthly Total ကိုသာ ဖျက်မည်ဖြစ်ပြီး "
        "Daily Data နှင့် အခြား Bot Data များကို မထိခိုက်ပါ။\n\n"
        "ဆက်လက်လုပ်ဆောင်မည်လား?",
        parse_mode="HTML",
        reply_markup=keyboard,
    )


async def monthly_all_clear_callback(update: Update, context: CallbackContext) -> None:
    """Confirm/cancel global Monthly Total clear, bound to the initiating admin."""
    query = update.callback_query
    if query is None:
        return
    message = query.message
    user = query.from_user
    if (
        message is None
        or getattr(getattr(message, "chat", None), "type", None) != "private"
        or user is None
        or user.id not in ADMIN_IDS
    ):
        await query.answer(
            "🔒 ADMIN_IDS များ၏ Bot PM ထဲတွင်သာ အသုံးပြုနိုင်ပါသည်။",
            show_alert=True,
        )
        return

    match = re.fullmatch(
        r"monthly_all_clear_(confirm|cancel)_([A-Za-z0-9_-]{8,20})",
        query.data or "",
    )
    if not match:
        await query.answer()
        return

    action, token = match.groups()
    pending = context.user_data.get("monthly_all_clear_pending") or {}
    created = pending.get("created_at")
    expired = (
        not isinstance(created, (int, float))
        or datetime.now().timestamp() - created > MONTHLY_ALL_CLEAR_TTL_SECONDS
    )
    if (
        expired
        or pending.get("token") != token
        or int(pending.get("user_id", 0)) != int(user.id)
    ):
        context.user_data.pop("monthly_all_clear_pending", None)
        await query.answer(
            "⌛ Confirm လုပ်ရန် သတ်မှတ်ထားသောအချိန် ကုန်ဆုံးသွားပါပြီ။",
            show_alert=True,
        )
        return

    if action == "cancel":
        context.user_data.pop("monthly_all_clear_pending", None)
        await query.answer()
        await query.edit_message_text(
            "↩️ Monthly All Clear Data ကို Cancel လုပ်လိုက်ပါပြီ။\n"
            "Database ထဲရှိ Monthly Data များ မပြောင်းလဲပါ။"
        )
        return

    result = clear_all_monthly_total_records(get_mongo_db())
    context.user_data.pop("monthly_all_clear_pending", None)
    if result is None:
        await query.answer()
        await query.edit_message_text(
            "❌ Database error ဖြစ်ပွားသဖြင့် Monthly Total Data များကို "
            "အပြည့်အဝ ရှင်းလင်းနိုင်ခြင်း မရှိပါ။ Database ကို စစ်ဆေးပါ။"
        )
        return

    if context.application.persistence:
        await context.application.persistence.flush()
    await query.answer()
    await query.edit_message_text(
        "✅ <b>Monthly All Clear Data ပြီးပါပြီ။</b>\n\n"
        f"👥 ရှင်းလင်းထားသော Group: <b>{result['groups']}</b> ခု\n"
        f"📊 ရှင်းလင်းထားသော Monthly records: <b>{result['submissions']}</b> ခု\n\n"
        "Group အားလုံး၏ Monthly Total Data များကို Database မှ ရှင်းလင်းပြီးပါပြီ။",
        parse_mode="HTML",
    )


async def reset_plus_command(update: Update, context: CallbackContext) -> None:
    """/reset_plus — ဤ chat ထဲးမှာ plus_counters ကိုသာ ရှင်လင်းသည်။"""
    message = _update_message(update)
    if message is None:
        logger.warning(
            "reset_plus_command received an update without a replyable message: %s",
            getattr(update, "update_id", "unknown"),
        )
        return
    current_chat = update.effective_chat.id
    keys_to_del = [k for k in plus_counters if k[0] == current_chat]

    if not keys_to_del:
        await _reply_custom(message, context.application.bot_data, "reset_plus_empty")
        return

    bot_data = context.application.bot_data
    keyboard = InlineKeyboardMarkup([[
        _confirmation_button(
            bot_data, "confirm_button", "resetplus_confirm", "success"
        ),
        _confirmation_button(
            bot_data, "cancel_button", "resetplus_cancel", "danger"
        ),
    ]])
    await _reply_custom(
        message,
        bot_data,
        "reset_plus_confirm",
        parse_mode="HTML",
        reply_markup=keyboard,
        count=len(keys_to_del),
    )


async def resetplus_callback(update: Update, context: CallbackContext) -> None:
    query = update.callback_query
    await query.answer()

    if query.data == "resetplus_cancel":
        await _edit_custom(query, context.application.bot_data, "reset_plus_cancelled")
        return

    if query.data != "resetplus_confirm" or not query.message:
        return

    current_chat = query.message.chat_id
    keys_to_del = [k for k in plus_counters if k[0] == current_chat]

    # The counter may have changed while the confirmation was open.
    if not keys_to_del:
        await _edit_custom(query, context.application.bot_data, "reset_plus_empty")
        return

    for k in keys_to_del:
        del plus_counters[k]
    for k in [k for k in plus_counted_msgs if k[0] == current_chat]:
        del plus_counted_msgs[k]
    save_plus_data()

    await _edit_custom(
        query,
        context.application.bot_data,
        "reset_plus_ok",
        count=len(keys_to_del),
    )


# ============================================================
# GUIDE
# ============================================================

# ============================================================
# GUIDE PAGES - Multi-page inline navigation
# ============================================================

GUIDE_PAGES = [
    {
        "title": "📖 Bot လမ်းညွှန် (1/5) — Report Form",
        "text": (
            "<b>📋 Report Form ပုံစံ</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "/form ကိုနှိပ်၍ template ကူးယူပါ။\n\n"
            "<b>ဖြည့်ရမည့် field များ:</b>\n"
            "• Gmail\n"
            "• Tele name\n"
            "• Username\n"
            "• Date\n"
            "• Age\n"
            "• Current work\n"
            "• Phone number\n"
            "• ID\n"
            "• Khaifa\n\n"
            "ဖြည့်ပြီးပါက group ထဲ paste လုပ်ပါ။"
        ),
    },
    {
        "title": "📖 Bot လမ်းညွှန် (2/5) — Data စီမံခန့်ခွဲမှု",
        "text": (
            "<b>📊 Data စီမံခန့်ခွဲမှု</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "<b>/showdata</b>\n"
            "ယနေ့ deposit data တစ်စုတစ်စည်းထုတ်ပေးသည်။\n\n"
            "<b>/cleardata</b>\n"
            "ယနေ့ data နှင့် plus counter ရှင်းလင်းသည်။\n"
            "⚠️ နေ့တိုင်း အလုပ်မဆင်းမီ သုံးပါ။\n\n"
            "<b>‼️ Data တစ်ခုတည်း ဖျက်နည်း:</b>\n"
            "Bot reply ပြန်သော message ကို\n"
            "<code>-</code> ဖြင့် reply ပြန်ပါ → ဆောင်ရွက်ပေးမည်။\n\n"
            "<b>/deposit_total</b> — Deposit report ကြည့်\n"
            "<b>/whatsapp_total</b> — WhatsApp report ကြည့်"
        ),
    },
    {
        "title": "📖 Bot လမ်းညွှန် (3/5) — Plus Counter",
        "text": (
            "<b>➕ Plus Counter စနစ်</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Message ကို <code>+</code> ဖြင့် reply ပြန်ပါ\n"
            "→ bot က <b>+1, +2, +3...</b> ရေတွက်ပေးမည်။\n\n"
            "မှားမိပါက <code>-</code> ဖြင့် reply → ပယ်ဖျက်ပေးမည်။\n\n"
            "<b>/total_plus</b> — Plus counter summary ကြည့်\n"
            "<b>/reset_plus</b> — Plus counter ရှင်းလင်း\n\n"
            "<b>🧮 Math Calculator</b>\n"
            "Bot PM ထဲတွင် expression ရိုက်ရုံဖြင့် တွက်ပေးသည်:\n"
            "ဥပမာ: <code>2+2</code>, <code>15*15</code>, <code>100/4</code>"
        ),
    },
    {
        "title": "📖 Bot လမ်းညွှန် (4/5) — ✉️ Feedback & Menu",
        "text": (
            "<b>✉️ Feedback ပေးပို့နည်း</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "/feedback ကိုနှိပ်ပြီး\n"
            "Admin ထံ မှတ်ချက်/အကြံပြုချက် ပေးပို့နိုင်သည်။\n\n"
            "<b>📱 Menu စီမံခန့်ခွဲမှု</b>\n"
             "<b>/menu</b> — Main menu ပြ\n"
             "<b>/start</b> — Bot စတင်ပြီး menu ပြ\n\n"
            "<b>🔎 Command အားလုံး:</b>\n"
            "<b>/help</b> ကိုနှိပ်ပြီး command list အပြည့်ကြည့်နိုင်သည်။"
        ),
    },
    {
        "title": "📖 Bot လမ်းညွှန် (5/5) — ⚠️ Duplicate ID သတိပေးပုံ",
        "text": (
            "<b>⚠️ ID Duplicate သတိပေးပုံစံ</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Duplicate စစ်ဆေးတွေ့ပါက bot က ဤပုံစံဖြင့် သတိပေးမည်:\n\n"
            "<i>⚠️ ဤ client သည် ရောက်ပြီးသားဖြစ်ပါသည်။⚠️\n"
            "အောက်တွင်ဖော်ပြထားသည်။ဘယ်အဆင့်ရောက်နေလဲမေးမြန်းပါ။\n"
            "Deposit - @example\n"
            "Gmail - example</i>\n\n"

            "━━━━━━━━━━━━━━━━━━━━\n"
            "🤖 <b>Bot owner</b> — @satepryin1khouklite1"
        ),
    },
]


def _guide_keyboard(page: int) -> InlineKeyboardMarkup:
    total = len(GUIDE_PAGES)
    row = []
    if page > 0:
        row.append(InlineKeyboardButton("⬅️ Back", callback_data=f"guide_page_{page - 1}"))
    row.append(InlineKeyboardButton("🏠 Home", callback_data="guide_page_0"))
    if page < total - 1:
        row.append(InlineKeyboardButton("Next ➡️", callback_data=f"guide_page_{page + 1}"))
    return InlineKeyboardMarkup([row])


async def guide_command(update: Update, context: CallbackContext) -> None:
    await save_chat_id(update.effective_chat.id, context, update.effective_chat.type)
    page = GUIDE_PAGES[0]
    await update.message.reply_text(
        f"{page['title']}\n━━━━━━━━━━━━━━━━━━━━\n\n{page['text']}",
        parse_mode='HTML',
        reply_markup=_guide_keyboard(0)
    )


async def guide_callback(update: Update, context: CallbackContext) -> None:
    query = update.callback_query
    await query.answer()
    page_idx = int(query.data.split("_")[-1])
    if page_idx < 0 or page_idx >= len(GUIDE_PAGES):
        return
    page = GUIDE_PAGES[page_idx]
    await query.edit_message_text(
        f"{page['title']}\n━━━━━━━━━━━━━━━━━━━━\n\n{page['text']}",
        parse_mode='HTML',
        reply_markup=_guide_keyboard(page_idx)
    )



# ============================================================
# MONTHLY TOTAL AUTO CLEAR (1st day, 07:00 AM Yangon time)
# ============================================================

async def _run_monthly_total_auto_clear(
    application: Application, now: datetime | None = None
) -> None:
    """Clear every group's previous-month totals once and notify all admins."""
    tz = get_yangon_tz()
    current = now or datetime.now(tz)
    if current.tzinfo is None:
        current = tz.localize(current)

    # The job is registered daily so startup/restart behaviour is simple;
    # actual deletion is strictly restricted to the first day of each month.
    if current.day != 1:
        return

    month_key = current.strftime("%Y-%m")
    previous_month = (current.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    result = auto_clear_all_monthly_total_records(get_mongo_db(), month_key)

    if result is None:
        logging.error(
            "Monthly Total auto-clear failed for %s: database operation failed",
            month_key,
        )
        for admin_id in ADMIN_IDS:
            try:
                await _send_custom(
                    application.bot,
                    admin_id,
                    application.bot_data,
                    "monthly_total_auto_clear_failed",
                    month=previous_month,
                )
            except Exception as exc:
                logging.warning(
                    "Monthly Total auto-clear failure notification to admin %s failed: %s",
                    admin_id,
                    exc,
                )
        return

    if result.get("already_cleared"):
        logging.info(
            "Monthly Total auto-clear for %s was already completed; skipping duplicate run",
            month_key,
        )
        return

    cleared_at = current.strftime("%Y-%m-%d %H:%M")
    logging.info(
        "Monthly Total auto-clear completed for %s: %s groups, %s records",
        previous_month,
        result.get("groups", 0),
        result.get("submissions", 0),
    )
    for admin_id in ADMIN_IDS:
        try:
            await _send_custom(
                application.bot,
                admin_id,
                application.bot_data,
                "monthly_total_auto_clear",
                month=previous_month,
                groups=result.get("groups", 0),
                submissions=result.get("submissions", 0),
                cleared_at=cleared_at,
            )
        except Exception as exc:
            logging.warning(
                "Monthly Total auto-clear notification to admin %s failed: %s",
                admin_id,
                exc,
            )


async def monthly_total_auto_clear_job(context: CallbackContext) -> None:
    await _run_monthly_total_auto_clear(context.application)


# ============================================================
# AUTO CLEAR JOB (runs daily at 07:00 AM Yangon time)
# ============================================================

async def auto_clear_job(context: CallbackContext) -> None:
    tz = get_yangon_tz()
    now = datetime.now(tz)
    prev_key = (now.date() - timedelta(days=1)).strftime('%Y-%m-%d')

    cleared_count = 0

    db = get_mongo_db()
    if db is not None:
        try:
            result = db["group_data"].delete_many({"date_key": prev_key})
            cleared_count = result.deleted_count
        except Exception as e:
            logging.warning(f"auto_clear_job MongoDB error: {e}")
    _delete_phone_id_reports_for_date(
        context.application.bot_data, prev_key, db=db
    )

    group_data = context.application.bot_data.get('group_data', {})
    for chat_id_str, days in list(group_data.items()):
        if prev_key in days:
            del days[prev_key]
            chat_id_int = int(chat_id_str)
            for k in [k for k in list(plus_counters.keys()) if k[0] == chat_id_int]:
                del plus_counters[k]
            for k in [k for k in list(plus_counted_msgs.keys()) if k[0] == chat_id_int]:
                del plus_counted_msgs[k]
            for k in [k for k in list(data_msg_map.keys()) if k[0] == chat_id_int]:
                del data_msg_map[k]
            clear_monthly_active_records(db, chat_id_str)

    save_plus_data()
    save_data_msg_map()

    if context.application.persistence:
        await context.application.persistence.flush()

    logging.info(f"auto_clear_job: cleared shift {prev_key} ({cleared_count} MongoDB docs)")

    for admin_id in ADMIN_IDS:
        try:
            await _send_custom(
                context.application.bot,
                admin_id,
                context.application.bot_data,
                "auto_clear",
                parse_mode="HTML",
                prev_key=prev_key,
                cleared_count=cleared_count,
            )
        except Exception as e:
            logging.warning(f"auto_clear_job notify admin {admin_id}: {e}")


# POST INIT
# ============================================================

async def post_init(application: Application) -> None:
    global _application_started, _application_started_at, _recovery_incident_active
    # Restore MongoDB-backed settings and schedules before rebuilding jobs.
    load_bot_config_from_mongo(application.bot_data)
    load_persistent_schedules(application.bot_data)
    # Compact the legacy per-submission collection into per-group/Khaifa counters.
    # Only still-active daily reply mappings are retained for '-' reversals.
    monthly_backfilled = backfill_active_records(get_mongo_db(), data_msg_map)
    if monthly_backfilled:
        save_data_msg_map()
        logging.info(
            "Monthly Total compact storage migration: %s legacy records consolidated",
            monthly_backfilled,
        )
    restore_schedules(application)
    tz = get_yangon_tz()
    application.job_queue.run_daily(
        auto_clear_job,
        time=time(hour=DAILY_AUTO_CLEAR_HOUR, minute=0, second=0, tzinfo=tz),
        name='auto_clear_daily'
    )
    application.job_queue.run_daily(
        monthly_total_auto_clear_job,
        time=time(hour=7, minute=0, second=0, tzinfo=tz),
        name='monthly_total_auto_clear_daily'
    )
    # Catch up when the service starts/restarts after 07:00 on the first day.
    startup_now = datetime.now(tz)
    if startup_now.day == 1 and (startup_now.hour, startup_now.minute) >= (7, 0):
        await _run_monthly_total_auto_clear(application, startup_now)
    public_commands = _public_bot_commands()
    admin_commands = _admin_bot_commands()

    # Schedule commands are listed in group chats only, never in private chats.
    await application.bot.set_my_commands(public_commands)
    await _refresh_group_schedule_commands(
        application.bot, application.bot_data
    )

    # Each configured admin keeps the admin-only commands in their private menu.
    for admin_id in _admin_command_menu_ids():
        try:
            await application.bot.set_my_commands(
                admin_commands,
                scope=BotCommandScopeChat(chat_id=admin_id),
            )
        except Exception as exc:
            logging.warning(
                "Could not set admin command menu for %s: %s", admin_id, exc
            )

    _application_started = True
    _application_started_at = time_module.monotonic()
    logging.info("Telegram application startup completed; recovery stability timer started.")
    if _recovery_incident_active:
        for admin_id in ADMIN_IDS:
            try:
                await application.bot.send_message(
                    chat_id=admin_id,
                    text="Bot recovery successful. Telegram polling and scheduled jobs have started again.",
                )
            except Exception as exc:
                logging.warning("Could not send recovery-success notice to admin %s: %s", admin_id, exc)
        _recovery_incident_active = False


# ============================================================
# ERROR HANDLER WITH ADMIN NOTIFICATION
# ============================================================

async def error_handler(update: object, context: CallbackContext) -> None:
    import traceback
    from telegram.error import Conflict, Forbidden, NetworkError, RetryAfter, TimedOut

    err = context.error

    # A bot removed from a group (or lacking permission) can no longer reply
    # there. Report this as an access issue, not as an application traceback.
    if isinstance(err, Forbidden):
        chat = update.effective_chat if isinstance(update, Update) else None
        user = update.effective_user if isinstance(update, Update) else None
        update_info = (
            f"\n👤 User: {user.full_name if user else 'N/A'} "
            f"(ID: {user.id if user else 'N/A'})"
            f"\n💬 Chat: {chat.title if chat and chat.title else 'N/A'} "
            f"(ID: {chat.id if chat else 'N/A'})"
        )
        access_msg = (
            "⚠️ BOT ACCESS RESTRICTED"
            f"{update_info}\n\n"
            f"Reason: {str(err)[:400]}\n\n"
            "The bot may have been removed/blocked or may no longer have "
            "the required permission. Re-add the bot to the group and "
            "restore the required permissions. No group data or schedules "
            "were deleted automatically."
        )
        logging.warning(
            "Telegram access denied (Forbidden). user_id=%s chat_id=%s error=%s",
            user.id if user else None,
            chat.id if chat else None,
            err,
        )
        for admin_id in ADMIN_IDS:
            try:
                await context.application.bot.send_message(
                    chat_id=admin_id,
                    text=access_msg,
                )
            except Exception as notify_error:
                logging.warning(
                    "Could not send access-restricted notice to admin %s: %s",
                    admin_id,
                    notify_error,
                )
        return

    # AIORateLimiter retries transient Flood Control responses. If all bounded
    # retries are exhausted, log the final cooldown without sending another
    # Telegram message that could itself trigger the same rate limit.
    if isinstance(err, RetryAfter):
        logging.warning(
            "Telegram Flood Control remained after automatic retries; "
            "request was not confirmed as sent (retry_after=%s seconds). "
            "Suppressing repetitive admin notification.",
            err.retry_after,
        )
        return

    if isinstance(err, Conflict):
        logging.warning("Telegram Conflict: another bot instance running.")
        return
    if isinstance(err, (NetworkError, TimedOut)):
        logging.warning(f"Network error (will retry): {err}")
        return

    logging.error(f"Unhandled error: {err}", exc_info=err)

    tb_str = "".join(traceback.format_exception(type(err), err, err.__traceback__))

    update_info = ""
    if isinstance(update, Update):
        chat = update.effective_chat
        user = update.effective_user
        update_info = (
            f"\n👤 User: {user.full_name if user else 'N/A'} (ID: {user.id if user else 'N/A'})\n"
            f"💬 Chat: {chat.title if chat and chat.title else 'PM'} (ID: {chat.id if chat else 'N/A'})"
        )

    # Plain text avoids secondary Telegram HTML-entity failures when exception
    # details, usernames, group titles, or tracebacks contain angle brackets.
    error_msg = (
        f"⚠️ BOT ERROR{update_info}\n\n"
        f"Error: {str(err)[:500]}\n\n"
        f"Traceback:\n{tb_str[-1500:]}"
    )

    for admin_id in ADMIN_IDS:
        try:
            await context.application.bot.send_message(
                chat_id=admin_id,
                text=error_msg,
            )
        except Exception as e:
            logging.warning(f"Could not notify admin {admin_id}: {e}")


# ============================================================
# MAIN
# ============================================================

def main():
    if not TOKEN:
        logging.error("BOT_TOKEN is not set!")
        return

    persistence = PicklePersistence(filepath=os.path.join(os.path.dirname(__file__), 'bot_data.pickle'))

    application = (
        Application.builder()
        .token(TOKEN)
        .persistence(persistence)
        .post_init(post_init)
        # Keep a safety margin below Telegram's published free limits and retry
        # server-requested cooldowns a bounded number of times.
        .rate_limiter(
            AIORateLimiter(
                overall_max_rate=25,
                overall_time_period=1.0,
                group_max_rate=17,
                group_time_period=60.0,
                max_retries=3,
            )
        )
        .connect_timeout(30.0)
        .read_timeout(30.0)
        .write_timeout(30.0)
        .pool_timeout(30.0)
        .build()
    )

    schedule_handler = ConversationHandler(
        entry_points=[
            CommandHandler("start", schedule_start_entry, filters=filters.ChatType.PRIVATE),
            CommandHandler("setschedule", setschedule_command, filters=filters.ChatType.GROUPS),
        ],
        states={
            SCHEDULE_SET_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, schedule_set_time)],
            SCHEDULE_SET_MESSAGE: [MessageHandler((filters.TEXT | filters.Sticker.ALL) & ~filters.COMMAND, schedule_set_message)],
            SCHEDULE_SELECT_TYPE: [CallbackQueryHandler(schedule_select_type, pattern=r'^sched_type_|^sched_cancel$')],
        },
        fallbacks=[
            CallbackQueryHandler(schedule_cancel, pattern=r'^sched_cancel$'),
            CommandHandler('cancel', schedule_cancel),
        ],
        allow_reentry=True,
    )
    application.add_handler(schedule_handler)
    application.add_handler(CallbackQueryHandler(
        schedule_pm_open_callback,
        pattern=r'^schedule_pm_open_(?:set|remove)$',
    ))
    application.add_handler(CallbackQueryHandler(
        schedule_remove_callback,
        pattern=r'^sched_remove_(?:pick_[A-Za-z0-9_-]+|delete_[A-Za-z0-9_-]+|cancel)$',
    ))

    # /setmsg — owner-only message customiser
    setmsg_handler = ConversationHandler(
        entry_points=[CommandHandler("setmsg", setmsg_start, filters=filters.ChatType.PRIVATE)],
        states={
            SETMSG_SELECT: [
                CallbackQueryHandler(
                    setmsg_page, pattern=r"^setmsg_page_[0-9]+$"
                ),
                CallbackQueryHandler(setmsg_select, pattern=r"^setmsg_"),
            ],
            PLUS_REACTION_AWAIT: [
                CommandHandler("reset", plus_reaction_receive),
                CommandHandler("cancel", plus_reaction_cancel),
                MessageHandler(filters.TEXT & ~filters.COMMAND, plus_reaction_receive),
            ],
            SETMSG_AWAIT: [
                CommandHandler("reset", setmsg_receive),
                CommandHandler("cancel", setmsg_cancel_conv),
                MessageHandler(filters.ALL & ~filters.COMMAND, setmsg_receive),
            ],
        },
        fallbacks=[
            CallbackQueryHandler(setmsg_cancel_conv, pattern=r'^setmsg_cancel$'),
            CommandHandler("cancel", setmsg_cancel_conv),
        ],
        allow_reentry=True,
        per_message=False,
    )
    application.add_handler(setmsg_handler)

    application.add_handler(MessageHandler(
        filters.ALL,
        ensure_reply_keyboard,
    ), group=-1)
    application.add_handler(CommandHandler("menu", main_menu_command))
    class _NumberWordsButtonFilter(filters.MessageFilter):
        def filter(self, message):
            if not message or not message.text:
                return False
            label = _normalize_schedule_keyboard_text(message.text)
            return label in _schedule_keyboard_labels(
                application.bot_data, "number_words_button"
            )

    application.add_handler(MessageHandler(
        _NumberWordsButtonFilter() & filters.ChatType.PRIVATE,
        number_words_start,
    ))
    # Dynamic filters use the supported PTB MessageFilter subclass API. They
    # read current /setmsg labels and retain aliases for already-shown keyboards.
    class _ScheduleMenuButtonFilter(filters.MessageFilter):
        def filter(self, message):
            if not message or not message.text:
                return False
            text = _normalize_schedule_keyboard_text(message.text)
            bot_data = application.bot_data
            labels = _schedule_keyboard_labels(bot_data, "schedule_menu_button")
            # Route labels still present on pre-deploy ReplyKeyboards to the
            # new management menu, never to a group-side workflow.
            labels.update(_schedule_keyboard_labels(bot_data, "schedule_set_button"))
            labels.update(_schedule_keyboard_labels(bot_data, "schedule_remove_button"))
            return text in labels

    schedule_menu_button_filter = (
        _ScheduleMenuButtonFilter() & filters.ChatType.GROUPS
    )

    application.add_handler(MessageHandler(
        schedule_menu_button_filter,
        schedule_management_menu,
    ))
    class _MainMenuButtonFilter(filters.MessageFilter):
        def filter(self, message):
            if not message or not message.text:
                return False
            label = _normalize_schedule_keyboard_text(message.text)
            return any(
                label in _schedule_keyboard_labels(application.bot_data, key)
                for key in _REPLY_KEYBOARD_BUTTON_KEYS
                if key != "number_words_button"
            )

    application.add_handler(MessageHandler(
        _MainMenuButtonFilter() & filters.UpdateType.MESSAGE,
        main_menu_text_handler,
    ))
    # Group /start remains unchanged; private /start is routed through the
    # schedule conversation entry point so a signed deep link can start state.
    application.add_handler(CommandHandler("start", start, filters=filters.ChatType.GROUPS))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("showdata", show_data))
    application.add_handler(CommandHandler("cleardata", clear_data))
    application.add_handler(CallbackQueryHandler(cleardata_callback, pattern=r'^cleardata_(confirm|cancel)$'))
    application.add_handler(CallbackQueryHandler(
        monthly_total_clear_callback,
        pattern=r"^monthly_clear_(?:start|confirm_[A-Za-z0-9_-]{8,20}|cancel_[A-Za-z0-9_-]{8,20})$",
    ))
    application.add_handler(CallbackQueryHandler(
        monthly_all_clear_callback,
        pattern=r"^monthly_all_clear_(?:confirm|cancel)_[A-Za-z0-9_-]{8,20}$",
    ))
    application.add_handler(CommandHandler("form", report_form_command))
    application.add_handler(CommandHandler("stats", stats))
    application.add_handler(CommandHandler("listusers", list_users))
    application.add_handler(CommandHandler("listgroups", list_groups))
    application.add_handler(
        CommandHandler(
            "allschedules", allschedules_command, filters=filters.ChatType.PRIVATE
        )
    )
    application.add_handler(CommandHandler("listschedules", listschedules_command))
    application.add_handler(CommandHandler("removeschedule", removeschedule_command))
    application.add_handler(CommandHandler("admin", admin_command))
    application.add_handler(CommandHandler("clearall", admin_clearall_command))
    application.add_handler(CommandHandler("resetplusall", admin_resetplusall_command))
    addbutton_handler = ConversationHandler(
        entry_points=[
            CommandHandler("addbutton", addbutton_command,
                           filters=filters.ChatType.PRIVATE),
        ],
        states={
            STARTBTN_AWAIT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND,
                               addbutton_receive),
            ],
        },
        fallbacks=[CommandHandler("cancel", addbutton_receive)],
        allow_reentry=True,
    )
    application.add_handler(addbutton_handler)
    application.add_handler(CommandHandler("removebutton", removebutton_command))
    application.add_handler(CommandHandler("listbuttons", listbuttons_command))
    application.add_handler(CallbackQueryHandler(removebutton_callback, pattern=r'^rmbtn_'))
    application.add_handler(CommandHandler("guide", guide_command))
    application.add_handler(CallbackQueryHandler(guide_callback, pattern=r'^guide_page_\d+$'))
    application.add_handler(CommandHandler("deposit_total", deposit_total_command))
    application.add_handler(CommandHandler("whatsapp_total", whatsapp_total_command))
    application.add_handler(CommandHandler("total_plus", total_plus_command))
    application.add_handler(CommandHandler("reset_plus", reset_plus_command))
    application.add_handler(CallbackQueryHandler(resetplus_callback, pattern=r'^resetplus_(confirm|cancel)$'))
    plus_reaction_handler = ConversationHandler(
        entry_points=[
            CommandHandler(
                "setplusreaction",
                plus_reaction_start,
                filters=filters.ChatType.PRIVATE,
            ),
        ],
        states={
            PLUS_REACTION_AWAIT: [
                CommandHandler("reset", plus_reaction_receive),
                CommandHandler("cancel", plus_reaction_cancel),
                MessageHandler(filters.TEXT & ~filters.COMMAND, plus_reaction_receive),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", plus_reaction_cancel),
        ],
        allow_reentry=True,
        per_message=False,
    )
    application.add_handler(plus_reaction_handler)

    application.add_handler(CallbackQueryHandler(clear_group_data_callback, pattern=r'^admin_clear_-?\d+$'))
    application.add_handler(CallbackQueryHandler(cancel_group_action, pattern='^admin_cancel$'))
    application.add_handler(CallbackQueryHandler(adminall_callback, pattern=r'^adminall_'))
    bot_settings_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(bot_settings_menu, pattern='^adm_botsettings$')],
        states={
            BOT_SETTINGS_SELECT: [
                CallbackQueryHandler(bot_settings_select, pattern='^admbs_(name|about|desc|photo)$'),
                CallbackQueryHandler(bot_settings_cancel, pattern='^admbs_cancel$'),
            ],
            BOT_SETTINGS_AWAITING: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, bot_settings_apply),
            ],
            BOT_SETTINGS_PHOTO: [
                MessageHandler(filters.PHOTO, bot_settings_photo_receive),
            ],
        },
        fallbacks=[
            CallbackQueryHandler(bot_settings_cancel, pattern='^admbs_cancel$'),
            CommandHandler('cancel', cancel_conversation),
        ],
        allow_reentry=True, per_message=False,
    )
    application.add_handler(bot_settings_handler)

    application.add_handler(CallbackQueryHandler(admin_panel_callback, pattern='^adm_'))





    feedback_handler = ConversationHandler(
        entry_points=[CommandHandler("feedback", start_feedback)],
        states={FEEDBACK_AWAITING: [MessageHandler(filters.TEXT & ~filters.COMMAND, process_feedback)]},
        fallbacks=[CommandHandler('cancel', cancel_conversation)],
        allow_reentry=True
    )
    application.add_handler(feedback_handler)

    broadcast_handler = ConversationHandler(
        entry_points=[CommandHandler("broadcast", broadcast_start, filters=filters.User(ADMIN_IDS))],
        states={
            BROADCAST_SELECT_CHAT: [CallbackQueryHandler(broadcast_select_chat, pattern='^bcast_id_')],
            BROADCAST_AWAITING_MESSAGE: [MessageHandler(
                (filters.TEXT | filters.PHOTO | filters.VIDEO | filters.Document.ALL |
                 filters.AUDIO | filters.ANIMATION | filters.VOICE | filters.VIDEO_NOTE |
                 filters.Sticker.ALL) & ~filters.COMMAND,
                broadcast_await_message
            )],
            BROADCAST_CONFIRMATION: [CallbackQueryHandler(broadcast_confirm, pattern='^bcast_confirm$')]
        },
        fallbacks=[
            CallbackQueryHandler(broadcast_cancel, pattern='^bcast_cancel$'),
            CommandHandler('cancel', cancel_conversation)
        ],
        allow_reentry=True
    )
    application.add_handler(broadcast_handler)


    application.add_handler(MessageHandler(filters.REPLY & filters.Regex(r'^\+$'), handle_plus_reply))
    application.add_handler(MessageHandler(filters.REPLY & filters.Regex(r'^\-$'), handle_minus_reply))
    application.add_handler(MessageHandler(filters.REPLY & filters.Regex(r'^(打枪|သာချန်း)$'), handle_daqiang_reply))

    # Green alert — fires independently in group=3 so deposit/whatsapp handlers are unaffected
    application.add_handler(MessageHandler(
        (filters.TEXT | filters.CAPTION) & ~filters.COMMAND & filters.ChatType.GROUPS,
        handle_green_report,
    ), group=3)

    application.add_handler(MessageHandler(
        (filters.TEXT | filters.CAPTION) & ~filters.COMMAND, handle_deposit_report
    ), group=1)
    application.add_handler(MessageHandler(
        (filters.TEXT | filters.CAPTION) & ~filters.COMMAND, handle_whatsapp_report
    ), group=1)
    application.add_handler(MessageHandler(
        filters.UpdateType.EDITED_MESSAGE & (filters.TEXT | filters.CAPTION), handle_deposit_report_edit
    ), group=1)
    application.add_handler(MessageHandler(
        filters.UpdateType.EDITED_MESSAGE & (filters.TEXT | filters.CAPTION), handle_whatsapp_report_edit
    ), group=1)

    application.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE, handle_pm_math
    ), group=2)

    application.add_handler(MessageHandler(
        (filters.TEXT & ~filters.COMMAND) | filters.CAPTION, extract_and_save_data
    ))

    application.add_error_handler(error_handler)

    global _active_application
    if _shutdown_requested:
        logger.info("Shutdown was requested during startup; skipping polling startup.")
        return False
    _active_application = application
    try:
        # Signal handling is owned by the recovery supervisor below. PTB still
        # performs its normal graceful stop sequence via stop_running().
        application.run_polling(
            poll_interval=1.0,
            drop_pending_updates=True,
            timeout=30,
            stop_signals=None,
        )
    finally:
        _active_application = None
    return True


# ============================================================
# PROCESS LIFECYCLE / RECOVERY
# ============================================================

_shutdown_requested = False
_active_application = None
_application_started = False
_application_started_at = None
_recovery_incident_active = False
_MAX_CONSECUTIVE_FAILURES = 5
_STABLE_RUNTIME_SECONDS = 300
_RESTART_DELAYS_SECONDS = (5, 10, 20, 40, 60)


def _handle_shutdown_signal(signum, _frame):
    """Log platform termination signals and let PTB shut down gracefully."""
    global _shutdown_requested
    _shutdown_requested = True
    try:
        signal_name = signal.Signals(signum).name
    except (ValueError, AttributeError):
        signal_name = str(signum)
    logger.warning(
        "Received process shutdown signal %s; stopping Telegram application gracefully.",
        signal_name,
    )
    application = _active_application
    if application is not None:
        try:
            application.stop_running()
        except Exception:
            logger.exception("Could not request graceful Telegram application stop.")


def _notify_admins_of_repeated_failure(failure_count: int) -> None:
    """Send one best-effort alert per recovery incident without blocking the event loop."""
    if not TOKEN:
        return
    api_url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    message = (
        "Bot runtime recovery is still failing. "
        f"Consecutive failures: {failure_count}. "
        "Automatic retries are continuing with increasing delays."
    )
    for admin_id in ADMIN_IDS:
        try:
            response = requests.post(
                api_url,
                json={"chat_id": admin_id, "text": message},
                timeout=(5, 10),
            )
            if not response.ok:
                logger.warning(
                    "Recovery alert was not delivered to admin %s (HTTP %s).",
                    admin_id,
                    response.status_code,
                )
        except requests.RequestException as exc:
            logger.warning("Recovery alert request failed for admin %s: %s", admin_id, exc)


def run_with_recovery():
    """
    Restart the polling application after unexpected exceptions or returns.
    Platform termination signals are never swallowed or restarted.
    """
    global _shutdown_requested, _application_started, _application_started_at, _recovery_incident_active
    _shutdown_requested = False
    _application_started = False
    _application_started_at = None

    watched_signals = (signal.SIGTERM, signal.SIGINT)
    previous_handlers = {}
    for signum in watched_signals:
        try:
            previous_handlers[signum] = signal.getsignal(signum)
            signal.signal(signum, _handle_shutdown_signal)
        except (ValueError, OSError):
            logger.warning("Could not register handler for signal %s.", signum)

    consecutive_failures = 0
    try:
        while not _shutdown_requested:
            if not TOKEN:
                logger.critical("BOT_TOKEN is not set; refusing to enter recovery loop.")
                return 1

            try:
                _application_started = False
                _application_started_at = None
                completed = main()
                if _shutdown_requested:
                    break
                if completed is False:
                    logger.critical("Bot startup was aborted; recovery loop will not retry.")
                    return 1

                # run_polling() is expected to block until a shutdown signal.
                # A normal return without such a signal is therefore unexpected.
                raise RuntimeError(
                    "Telegram polling stopped unexpectedly without SIGTERM/SIGINT."
                )
            except Exception:
                if _shutdown_requested:
                    break
                if _application_started and _application_started_at is not None:
                    runtime_seconds = time_module.monotonic() - _application_started_at
                    if runtime_seconds >= _STABLE_RUNTIME_SECONDS:
                        consecutive_failures = 0
                    else:
                        logger.warning(
                            "Application stopped after only %.1f seconds; "
                            "keeping the consecutive-failure count.",
                            runtime_seconds,
                        )
                consecutive_failures += 1
                _recovery_incident_active = True
                if consecutive_failures == 2:
                    _notify_admins_of_repeated_failure(consecutive_failures)
                logger.exception(
                    "Telegram application terminated unexpectedly "
                    "(consecutive_failure=%s/%s).",
                    consecutive_failures,
                    _MAX_CONSECUTIVE_FAILURES,
                )
                if consecutive_failures >= _MAX_CONSECUTIVE_FAILURES:
                    logger.critical(
                        "Recovery limit reached after %s consecutive failures; "
                        "exiting so the hosting platform can report/restart the process.",
                        consecutive_failures,
                    )
                    raise

                delay_index = min(
                    consecutive_failures - 1,
                    len(_RESTART_DELAYS_SECONDS) - 1,
                )
                delay = _RESTART_DELAYS_SECONDS[delay_index]
                logger.warning(
                    "Restarting Telegram application in %s seconds.",
                    delay,
                )
                # Sleep in short intervals so a Render SIGTERM is handled promptly.
                deadline = time_module.monotonic() + delay
                while not _shutdown_requested:
                    remaining = deadline - time_module.monotonic()
                    if remaining <= 0:
                        break
                    time_module.sleep(min(1.0, remaining))
            else:
                consecutive_failures = 0
    finally:
        for signum, previous in previous_handlers.items():
            try:
                signal.signal(signum, previous)
            except (ValueError, OSError):
                logger.warning("Could not restore handler for signal %s.", signum)

    logger.info("Bot process shutdown completed cleanly.")
    return 0


if __name__ == '__main__':
    keep_alive()
    raise SystemExit(run_with_recovery())
