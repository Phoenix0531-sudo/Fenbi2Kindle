from domain.models import LETTERS


def save_answer(self, session_id, seq, number, choice):
    s = self.session(session_id)
    if seq <= s["seq"]:
        return s
    if (
        s["state"] != "ANSWERING"
        or not 1 <= number <= s["total"]
        or choice not in LETTERS
    ):
        raise ValueError("当前无法保存这道题的答案")
    s = dict(s, seq=seq, answers={**s["answers"], str(number): choice})
    self.store.save(s)
    return s
