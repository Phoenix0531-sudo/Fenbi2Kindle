def prepare_submit(self, session_id, seq, choices):
    s = self.session(session_id)
    if s["state"] in ("SYNCING", "SUBMITTED", "ANALYZING"):
        return s
    if s["state"] != "ANSWERING" or seq <= s["seq"]:
        raise ValueError("当前无法提交，请刷新页面")
    expected = {str(i) for i in range(1, s["total"] + 1)}
    if set(choices) != expected or choices != s["answers"]:
        raise ValueError("服务端作答未齐，请补全后提交")
    return self.transition(s, "SYNCING", seq=seq)
