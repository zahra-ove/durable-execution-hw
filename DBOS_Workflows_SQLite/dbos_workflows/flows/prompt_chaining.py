from dbos import DBOS
from fault import interrupt
from model import chat, user_message


@DBOS.step()
def summarize_ticket(ticket, mode):
    print("MODEL summarize_ticket", flush=True)
    return chat(mode, "مشکل مشتری را در یک جمله خلاصه کن.", [user_message(ticket)],
                fixture="مشتری برای یک سفارش دو بار پرداخت کرده است.")


@DBOS.step()
def draft_reply(summary, mode):
    interrupt("after-summary")
    print("MODEL draft_reply", flush=True)
    return chat(mode, "یک پاسخ فارسی کوتاه بر اساس خلاصه بنویس و شماره سفارش را بخواه.",
                [user_message(summary)],
                fixture=f"درباره این گزارش: «{summary}» لطفاً شماره سفارش را برای پیگیری بفرستید.")


@DBOS.workflow()
def prompt_chaining(ticket, mode):
    summary = summarize_ticket(ticket, mode)
    return draft_reply(summary, mode)
