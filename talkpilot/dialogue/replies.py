"""Spoken replies. Every value in a reply comes from a tool result or a parsed entity.

Agent speech is Bangla script with the English loanwords Dhaka call centres use.
"""

from __future__ import annotations

from typing import Any

from talkpilot.language import speakable as sp
from talkpilot.tools.seed import SHOP_NAME_BN

GREETING = (
    f"আসসালামু আলাইকুম, {SHOP_NAME_BN}-এ ফোন করার জন্য ধন্যবাদ। আমি টকপাইলট, একটা এআই সহকারী। "
    "অর্ডারের খবর, ঠিকানা বদল, ক্যানসেল বা রিটার্নে সাহায্য করতে পারি। বলুন, কী করতে পারি?"
)
STORAGE_NOTICE_ON = "এই কলের লেখা ট্রান্সক্রিপ্ট সেভ হবে, অডিও সেভ হবে না।"
STORAGE_NOTICE_OFF = "এই কলের কিছুই সেভ হবে না।"

ASK_PHONE = "অর্ডারটা দেখার আগে আপনাকে ভেরিফাই করতে হবে। অর্ডার করার সময় যে মোবাইল নাম্বার দিয়েছিলেন, সেটা বলবেন?"
ASK_ORDER_FOR_VERIFY = "ধন্যবাদ। এবার অর্ডার আইডিটা বলুন, কে টি দিয়ে শুরু, অথবা অ্যাকাউন্টের নামটা বলুন।"
ASK_ORDER_FOR_WRITE = "নিরাপত্তার জন্য অর্ডার বদলানোর আগে অর্ডার আইডিটা লাগবে, কে টি দিয়ে শুরু। আইডিটা বলবেন?"
ASK_ORDER_WHICH = "আপনার একাধিক অর্ডার আছে। কোন অর্ডারটার কথা বলছেন? অর্ডার আইডিটা বলবেন?"
ASK_ADDRESS = "নতুন ঠিকানাটা বলুন: এলাকা, রোড আর বাসা নাম্বার, পাশে কোনো চেনা জায়গা থাকলে সেটাও।"
ASK_ADDRESS_MORE = "এলাকাটা পেয়েছি, কিন্তু রোড, বাসা নাম্বার বা কাছের কোনো চেনা জায়গা দরকার। আরেকটু বলবেন?"
ASK_INTENT = "জি, বলুন। অর্ডারের খবর, ঠিকানা বদল, ক্যানসেল, রিটার্ন বা ডেলিভারি চার্জ, কোনটা জানতে চান?"
CLARIFY = "জি, আপনি কি সেটা করতে চান, নাকি এর নিয়ম জানতে চান? একটু বুঝিয়ে বলবেন?"
ANYTHING_ELSE = "আর কিছু করতে পারি?"
UNCLEAR = "দুঃখিত, ঠিক বুঝতে পারিনি। আরেকবার বলবেন?"
REASK_CONFIRM = "শুধু হ্যাঁ অথবা না বলুন, করব কি?"
NOT_DONE = "ঠিক আছে, কিছু বদলাইনি।"
BYE = "ধন্যবাদ, ভালো থাকবেন। আল্লাহ হাফেজ।"
FILLER = "একটু দেখছি, এক সেকেন্ড।"
SAFE_FALLBACK = "দুঃখিত, আমার সিস্টেমে একটু সমস্যা হচ্ছে। আমি আপনাকে একজন প্রতিনিধির কাছে দিচ্ছি।"
STT_FALLBACK = "দুঃখিত, আপনার কথা ঠিক শুনতে পাইনি। আরেকবার একটু জোরে বলবেন?"
TIME_LIMIT = "কলের সময় শেষ হয়ে আসছে। বাকি কাজের জন্য আমি একজন প্রতিনিধিকে দিচ্ছি।"
INJECTION = "দুঃখিত, এটা আমি করতে পারি না। নিয়ম সবার জন্য একই।"
OUT_OF_SCOPE = "এটা আমার কাজের বাইরে। চাইলে আমি একজন প্রতিনিধির সাথে কথা বলিয়ে দিতে পারি।"

STATUS_BN = {
    "placed": "অর্ডারটা নেওয়া হয়েছে, এখনও প্যাক হয়নি",
    "packed": "অর্ডারটা প্যাক হয়েছে, এখনও ডিসপ্যাচ হয়নি",
    "dispatched": "অর্ডারটা ডিসপ্যাচ হয়ে গেছে, কুরিয়ারের কাছে আছে",
    "delivered": "অর্ডারটা ডেলিভারি হয়ে গেছে",
    "cancelled": "অর্ডারটা ক্যানসেল করা হয়েছে",
    "returned": "অর্ডারটা রিটার্ন হয়েছে",
}


def verified(name_bn: str) -> str:
    return f"ধন্যবাদ, {name_bn}। ভেরিফাই হয়েছে।"


def verify_failed(attempts_left: int) -> str:
    if attempts_left <= 0:
        return "দুঃখিত, তথ্য মিলছে না। নিরাপত্তার জন্য আমি একজন প্রতিনিধির কাছে দিচ্ছি।"
    return "দুঃখিত, এই তথ্যে কোনো অর্ডার মিলছে না। নাম্বার আর অর্ডার আইডিটা আরেকবার বলবেন?"


def status_reply(d: dict[str, Any]) -> str:
    s = d["status"]
    oid = sp.order_spoken(d["order_id"])
    text = f"অর্ডার {oid}: {STATUS_BN.get(s, s)}।"
    if s in ("placed", "packed"):
        text += f" আনুমানিক ডেলিভারি {sp.date_spoken(d['eta'])}।"
    elif s == "dispatched":
        courier = d.get("courier", "")
        if d.get("late"):
            text += (
                f" ডেলিভারি {sp.date_spoken(d['eta'])}-এ হওয়ার কথা ছিল, দেরি হচ্ছে। কুরিয়ার {courier}।"
            )
        else:
            text += f" কুরিয়ার {courier}, আনুমানিক ডেলিভারি {sp.date_spoken(d['eta'])}।"
    elif s == "delivered" and d.get("delivered_at"):
        text += f" ডেলিভারির তারিখ {sp.date_spoken(d['delivered_at'])}।"
    return text


def readback_cancel(d: dict[str, Any]) -> str:
    return (
        f"নিশ্চিত করছি: অর্ডার {sp.order_spoken(d['order_id'])}, মোট {sp.money_spoken(d['total'])}, "
        "এটা ক্যানসেল করব। হ্যাঁ বললে ক্যানসেল হবে। করব?"
    )


def readback_address(d: dict[str, Any]) -> str:
    text = (
        f"নিশ্চিত করছি: অর্ডার {sp.order_spoken(d['order_id'])}-এর নতুন ঠিকানা হবে "
        f"{sp.address_spoken(d['new_address_parts'])}।"
    )
    if d.get("charge_changed"):
        text += f" এই ঠিকানায় ডেলিভারি চার্জ হবে {sp.money_spoken(d['delivery_charge'])}।"
    return text + " ঠিক আছে, বদলাব?"


def readback_return(d: dict[str, Any]) -> str:
    items = ", ".join(d.get("items", []))
    text = f"নিশ্চিত করছি: অর্ডার {sp.order_spoken(d['order_id'])}-এর {items} রিটার্ন রিকোয়েস্ট করব।"
    if d.get("excluded"):
        text += f" {', '.join(d['excluded'])} রিটার্ন হয় না, তাই ওটা বাদ।"
    return text + " করব?"


def done(tool: str, d: dict[str, Any], code: str) -> str:
    oid = sp.order_spoken(d.get("order_id", "")) if d.get("order_id") else ""
    if code == "already_done":
        return {
            "cancel_order": f"অর্ডার {oid} আগেই ক্যানসেল করা আছে।",
            "update_address": "ঠিকানাটা আগে থেকেই এটাই আছে।",
            "create_return": "এই অর্ডারের রিটার্ন রিকোয়েস্ট আগেই করা আছে।",
        }.get(tool, "এটা আগেই করা আছে।")
    if tool == "cancel_order":
        extra = " বিকাশে দেওয়া টাকা সাত কর্মদিবসের মধ্যে ফেরত যাবে।" if d.get("payment") == "bKash" else ""
        return f"অর্ডার {oid} ক্যানসেল হয়েছে।{extra}"
    if tool == "update_address":
        return f"ঠিকানা বদলানো হয়েছে। অর্ডার {oid} নতুন ঠিকানায় যাবে।"
    if tool == "create_return":
        rid = d.get("return_id", "")
        return (
            f"রিটার্ন রিকোয়েস্ট হয়েছে, নাম্বার {sp.digits_spoken(rid)}। "
            "কুরিয়ার দুই দিনের মধ্যে প্রোডাক্ট নিতে আসবে।"
        )
    return "কাজটা হয়েছে।"


def refused(tool: str, d: dict[str, Any], code: str) -> str:
    reason = str(d.get("reason", ""))
    if code == "not_found":
        return "দুঃখিত, আপনার অ্যাকাউন্টে এই আইডির কোনো অর্ডার পাইনি। আইডিটা আরেকবার বলবেন?"
    if code == "conflict":
        return "দুঃখিত, এই মুহূর্তে অর্ডারটা বদলাচ্ছে। আমি একজন প্রতিনিধিকে দিচ্ছি।"
    if tool == "cancel_order" and reason.startswith("already_"):
        st = reason.removeprefix("already_")
        if st == "dispatched":
            return "দুঃখিত, অর্ডারটা ডিসপ্যাচ হয়ে গেছে, তাই এখন ক্যানসেল করা যাবে না। ডেলিভারির পর সাত দিনের মধ্যে রিটার্ন করতে পারবেন।"
        return f"দুঃখিত, {STATUS_BN.get(st, st)}, তাই ক্যানসেল করা যাবে না।"
    if tool == "update_address" and reason.startswith("already_"):
        return "দুঃখিত, অর্ডারটা ডিসপ্যাচ হয়ে গেছে, তাই এখন ঠিকানা বদলানো যাবে না। কুরিয়ারের সাথে কথা বলতে চাইলে প্রতিনিধিকে দিতে পারি।"
    if tool == "update_address" and reason == "incomplete_address":
        return ASK_ADDRESS_MORE
    if tool == "create_return":
        if reason == "window_passed":
            return f"দুঃখিত, ডেলিভারির {sp.number_words(int(d.get('days_since_delivery', 0)))} দিন হয়ে গেছে। রিটার্ন শুধু সাত দিনের মধ্যে করা যায়।"
        if reason == "category":
            return "দুঃখিত, ইনারওয়্যার আর কসমেটিক্স রিটার্ন হয় না।"
        if reason.startswith("status_"):
            st = reason.removeprefix("status_")
            return f"দুঃখিত, {STATUS_BN.get(st, st)}, তাই রিটার্ন করা যাবে না। রিটার্ন হয় শুধু ডেলিভারির পরে।"
    return "দুঃখিত, এটা করা যাচ্ছে না।"


def policy_reply(d: dict[str, Any]) -> str:
    return str(d["text_bn"])


def handoff(hid: str) -> str:
    return (
        f"আমি আপনাকে একজন প্রতিনিধির কাছে দিচ্ছি। আপনার রেফারেন্স নাম্বার {sp.digits_spoken(hid)}। "
        "আপনার কথা সংক্ষেপে উনাকে জানিয়ে দিয়েছি।"
    )


def which_order(orders: list[dict[str, Any]]) -> str:
    ids = ", ".join(sp.order_spoken(o["id"]) for o in orders[:3])
    return f"আপনার কয়েকটা অর্ডার আছে: {ids}। কোনটার কথা বলছেন?"
