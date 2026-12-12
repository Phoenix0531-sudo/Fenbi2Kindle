import base64
import io
import json
from urllib.request import Request, urlopen

from domain.models import validate_question


class Vision:
    def __init__(self, config, layout):
        self.layout = layout
        self.config = config
        self.failed_image = None

    def ask(self, image, prompt, validate):
        buf = io.BytesIO()
        image.save(buf, 'PNG')
        data = buf.getvalue()
        url = 'data:image/png;base64,' + base64.b64encode(data).decode('ascii')
        content = [{'type':'text', 'text': '只输出JSON。逐字抄录，不总结，不推测答案。' + prompt},
                   {'type':'image_url', 'image_url': {'url':url}}]
        models = self.config['models']
        for model in (models[0], models[1], models[1]):
            payload = dict(model=model, temperature=0, messages=[dict(role='user',content=content)])
            req = Request(self.config['url'], json.dumps(payload).encode(),
                          {'Authorization':'Bearer '+self.config['token'], 'Content-Type':'application/json'})
            try:
                with urlopen(req, timeout=45) as res:
                    text = json.load(res)['choices'][0]['message']['content']
                value = validate(json.loads(text))
                self.failed_image = None
                return value
            except (OSError, ValueError, KeyError, IndexError, TypeError):
                continue
        self.failed_image = data
        raise ValueError('识别异常，请直接看图')

    def navigation(self, frame):
        def valid(v):
            if not isinstance(v,dict) or v.get('page') not in ('practice','module','all','other'):
                raise ValueError('页面异常')
            if v['page'] in ('module','all') and not (isinstance(v.get('target'),list) and len(v['target']) == 2 and all(type(x) is int for x in v['target'])):
                raise ValueError('定位异常')
            return v
        nav = self.ask(frame, '若为正在做题的专项练习且可见交卷和答题卡，返回 {"page":"practice","total":答题卡分母或null}。其余页面统一返回 {"page":"other"}。', valid)
        if nav['page'] == 'practice':
            return nav
        panel = frame.crop(self.layout['module_panel'])
        def row(v):
            if v.get('page') not in ('module','all','other'):
                raise ValueError('未知模块')
            return v
        return self.ask(panel, '这是专项练习列表局部图。若首行是政治理论且下一行明确显示全部及去练习则返回 {"page":"all"}，若首行是政治理论且折叠返回 {"page":"module"}，否则返回 {"page":"other"}。', row)

    def question(self, frame):
        return self.ask(frame, '只抄录顶部第一道完整题，忽略后续题，不输出题号。返回 {"stem":"完整题干","options":{"A":"全文","B":"全文","C":"全文","D":"全文"},"selected":null}。selected 是界面上实际已选选项字母，没选用null。选项文字不含选项标签。看不全请返回 {}。', validate_question)
