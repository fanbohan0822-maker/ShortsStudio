"""Import one prepared episode into a local ArcReel project with a blank script."""
import argparse
import hashlib
import http.client
import json
import math
from pathlib import Path
import re
import uuid

from arc_client import connect
from build import rows


def upload(project, key, file):
    boundary = uuid.uuid4().hex
    header = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
              f'filename="input{file.suffix.lower()}"\r\n'
              'Content-Type: application/octet-stream\r\n\r\n').encode()
    tail = f'\r\n--{boundary}--\r\n'.encode()
    conn = http.client.HTTPConnection('127.0.0.1', 1241, timeout=120)
    try:
        conn.putrequest('POST', f'/api/v1/projects/{project}/materials/upload-ticket')
        conn.putheader('Authorization', 'Bearer ' + key)
        conn.putheader('Content-Type', 'multipart/form-data; boundary=' + boundary)
        conn.putheader('Content-Length', str(len(header) + file.stat().st_size + len(tail)))
        conn.endheaders(header)
        with file.open('rb') as stream:
            conn.send(stream)
        conn.send(tail)
        response = conn.getresponse()
        if response.status >= 400:
            raise RuntimeError(file.name, response.status)
        return json.load(response)['upload_ticket']
    finally:
        conn.close()


def plan(folder):
    files = {}
    folder = folder.resolve()

    def ref(name, formats):
        path = (folder / name).resolve()
        if path.parent != folder or path.suffix.lower() not in formats or not path.is_file():
            raise ValueError('缺失或不支持的素材 ' + name)
        if name not in files:
            with path.open('rb') as stream:
                files[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        return files[name]

    images = {'.png', '.webp', '.jpg', '.jpeg'}
    ops = []
    length = 0
    for file, seconds, _, _ in rows(folder / 'shots.txt'):
        duration = float(seconds)
        if not 0 < duration < math.inf:
            raise ValueError(file)
        length += duration
        source = ref(file, images | {'.mp4', '.mov', '.webm'})
        timing = (dict(duration=duration) if Path(file).suffix.lower() in images
                  else dict(trim=dict(source_in=0, source_out=duration)))
        ops.append(dict(op='insert', after=None, source_volume=0, material_id=source, **timing))
    if not ops:
        raise ValueError('空镜头表')
    ops.reverse()  # Each insert targets the beginning of the timeline.
    audio = list(rows(folder / 'audio.txt'))
    gains = [float(g) for _, _, g in audio]
    if not all(map(math.isfinite, gains)):
        raise ValueError('音量无效')
    peak = max([0] + gains)
    roles = {'voice': 'voiceover', 'music': 'music', 'rain': 'ambience'}
    for file, start, gain in audio:
        if not 0 <= float(start) < length:
            raise ValueError('音轨起点越界 ' + file)
        source = ref(file, {'.wav', '.mp3', '.m4a', '.flac'})
        ops.append(dict(op='add_audio', role=roles.get(Path(file).stem.lower(), 'sfx'),
                        material_id=source, start=float(start),
                        volume=round(10 ** ((float(gain) - peak) / 20), 4)))
    return files, ops


def run(folder, project, episode, apply=False):
    if not re.fullmatch('[a-zA-Z0-9-]+', project) or episode < 1:
        raise ValueError('项目或集号无效')
    files, ops = plan(folder)
    label = 'ShortsStudio-' + hashlib.sha256(json.dumps(ops, sort_keys=True).encode()).hexdigest()[:16]
    call, key = connect(project)
    matches = [row for row in call('get_timeline', view='list', episode=episode)['edit_timelines']
               if row['name'] == label and row['episode'] == episode]
    if len(matches) > 1:
        raise ValueError('存在同名时间线，请先核对')
    if matches and matches[0]['revision'] != 1:
        print('已存在，保留当前版本', label)
        return matches[0]['id']
    library = {}
    offset = 0
    while True:
        items = call('list_materials', scope='project', offset=offset, limit=50)['materials']['items']
        for item in items:
            library[item['content_digest']] = item['id']
        if not items:
            break
        offset += len(items)
    print(label, '需上传', len(set(files.values()) - library.keys()), '个文件')
    if not apply:
        return None
    for file, digest in files.items():
        if digest not in library:
            ticket = upload(project, key, folder / file)
            item = call('import_material', upload_ticket=ticket, name=file)['material']
            if item['content_digest'] != digest:
                raise ValueError('素材校验不符 ' + file)
            library[digest] = item['id']
    for op in ops:
        op['material_id'] = library[op['material_id']]
    if matches:
        timeline = matches[0]['id']
    else:
        created = call('create_timeline', episode=episode, name=label)['edit_timeline']
        timeline = created['timeline']['id']
    state = call('get_timeline', view='detail', timeline=timeline)['edit_timeline']
    if state['clips'] or state['audio_clips'] or state['revision'] != 1:
        raise ValueError('只导入到初始空时间线，已保留原内容')
    call('edit_timeline', timeline=timeline, base_revision=1, operations=ops, summary=label)
    return timeline


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('project')
    parser.add_argument('episode', type=int)
    parser.add_argument('--apply', action='store_true')
    print(run(**vars(parser.parse_args())) or '预检完成')
