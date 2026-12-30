"""Exercise ArcReel v1.2.0 with synthetic text only. Creates one local demo."""
import uuid

from arc_client import connect


def main():
    name = "studio-" + uuid.uuid4().hex[:10]
    call, _ = connect(name)
    parts = ["雨夜，手机响了。\n来电显示是莉莉。\n", "她说：“别上车。”"]
    story = "".join(parts)
    print("创建本机测试项目", name)
    call("create_project", name=name, content_mode="drama")
    call("upload_source", filename="story.txt", content=story)
    window = call("read_source_window")["source_window"]
    if window["text"] != story:
        raise ValueError("原文不一致")
    cuts = [{"end": len(parts[0])}, {"end": len(story)}]
    batch = call("cut_episodes", revision=window["revision"], cuts=cuts)["source_cut"]
    saved = [call("get_episode_source", episode_id=i)["source"]["text"]
             for i in batch["episode_ids"]]
    if saved != parts or not batch["source_exhausted"]:
        raise ValueError("分集结果与输入不一致")
    print("两集逐字核对通过")


if __name__ == "__main__":
    main()
