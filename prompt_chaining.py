"""Place beside durable.py and llm.py in the Week 3 harness directory."""
from hashlib import sha256

from durable import Workflow
from llm import chat


def ask(instruction, text):
    messages = [
        {"role": "system", "content": instruction},
        {"role": "user", "content": text},
    ]
    return chat(messages).text


def summarize_ticket(ticket):
    return ask("مشکل مشتری را فقط در یک جمله فارسی خلاصه کن. فقط اطلاعات پیام را بنویس.", ticket)


def draft_reply(summary):
    return ask("از روی این خلاصه، یک پاسخ کوتاه فارسی برای مشتری بنویس. "
               "برای پیگیری، شماره سفارش را بخواه. وعده بازپرداخت نده.", summary)


def run(ticket):
    # The same ticket text resumes this teaching example.
    ticket_id = sha256(ticket.encode("utf-8")).hexdigest()[:16]
    wf = Workflow(f"prompt-chain-{ticket_id}")
    summary = wf.step("summarize-ticket", summarize_ticket, ticket)
    reply = wf.step("draft-reply", draft_reply, summary)
    return reply


if __name__ == "__main__":
    print(run("سلام، دیروز یک سفارش ثبت کردم ولی دو بار از حسابم پول کم شده."))
