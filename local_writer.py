"""CPU inference for the project-local Qwen3 GGUF."""
import json
import sys
import threading
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent/'projects'
MODEL = ROOT/'qwen.gguf'
LOCK = threading.Lock()


@lru_cache(maxsize=1)
def load():
    if not MODEL.is_file():
        raise ValueError('请先安装本机 Qwen3 模型')
    sys.path.append(str(ROOT/'writer_lib'))
    try:
        from llama_cpp import Llama, LlamaGrammar
        model = Llama(model_path=str(MODEL), n_ctx=8192, n_threads=4, verbose=False)
        return model,LlamaGrammar
    except (ImportError,OSError,RuntimeError,ValueError) as exc:
        raise ValueError('本机模型加载失败，请检查模型和 CPU 依赖') from exc


def screenplay(system, content, fields, count):
    with LOCK:
        model,grammar_class = load()
        properties = {key:dict(type='string',minLength=0 if key in ('dialogue','narration') else 1)
                      for key in fields}
        shot = dict(type='object',properties=properties,
                    required=list(fields),additionalProperties=False)
        schema = dict(type='object',properties=dict(summary=dict(type='string',minLength=1),
                      shots=dict(type='array',items=shot,minItems=count,maxItems=count)),
                      required=['summary','shots'],additionalProperties=False)
        grammar = grammar_class.from_json_schema(json.dumps(schema),verbose=False)
        context=json.loads(content)
        material = dict(
            前情仅供参考=context.get('previous',''),
            人物=[{key:role.get(key) for key in ('name','aliases','looks','refs')} for role in context.get('roles',[])],
            已知事件=[note.get('events',[]) for note in context.get('memory',[])],
            本集要求=context.get('brief',''),
            本集必须呈现的剧情=[dict(原文=s['text'],秒数=round(s['frames']/30,2)) for s in context['shots']])
        content=json.dumps(material,ensure_ascii=False)
        prompt = (f'<|im_start|>system\n{system}\n每个字段简短，避免重复。<|im_end|>\n'
                  f'<|im_start|>user\n{content.replace("<|","＜|")}\n只改编最后的本集剧情，summary写本集新事件，避免复述前情。严格遵循本集要求，注意旁白语种。/no_think<|im_end|>\n'
                  '<|im_start|>assistant\n<think>\n\n</think>\n\n')
        available = model.n_ctx()-len(model.tokenize(prompt.encode(),special=True))-8
        if available < 120*count+100:
            raise ValueError('本集超过 Qwen3 上下文容量，请缩短要求或切换兼容接口')
        result = model(prompt,grammar=grammar,max_tokens=min(available,450*count+300),
                       temperature=0.35,repeat_penalty=1.08,stop=['<|im_end|>'])
        try:
            return json.loads(result['choices'][0]['text'])
        except json.JSONDecodeError:
            raise ValueError('本机模型输出未完成，请缩短本集后重试') from None
