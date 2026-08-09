import json
import re
import sys
from pathlib import Path

from docx import Document
from docx.document import Document as DocumentType
from docx.table import Table
from docx.text.paragraph import Paragraph
from pptx import Presentation


def iter_blocks(parent):
    body = parent.element.body
    for child in body.iterchildren():
        if child.tag.endswith('}p'):
            yield Paragraph(child, parent)
        elif child.tag.endswith('}tbl'):
            yield Table(child, parent)


def paragraph_kind(paragraph):
    style = (paragraph.style.name if paragraph.style else '').lower()
    if style.startswith('heading'):
        match = re.search(r'(\d+)', style)
        return f'h{min(int(match.group(1)), 4)}' if match else 'h2'
    if 'title' in style:
        return 'h1'
    if 'list' in style:
        return 'li'
    if 'answer' in style:
        return 'answer'
    if 'question' in style:
        return 'question'
    return 'p'


def extract_docx(path):
    doc = Document(path)
    blocks = []
    for block in iter_blocks(doc):
        if isinstance(block, Paragraph):
            text = block.text.strip()
            if text:
                blocks.append({'type': paragraph_kind(block), 'text': text})
        else:
            rows = []
            for row in block.rows:
                cells = [re.sub(r'\s+', ' ', cell.text).strip() for cell in row.cells]
                if any(cells):
                    rows.append(cells)
            if rows:
                blocks.append({'type': 'table', 'rows': rows})
    return blocks


def extract_pptx(path):
    presentation = Presentation(path)
    slides = []
    for number, slide in enumerate(presentation.slides, 1):
        texts = []
        for shape in slide.shapes:
            text = getattr(shape, 'text', '').strip()
            if text:
                texts.extend(line.strip() for line in text.splitlines() if line.strip())
        if texts:
            slides.append({'number': number, 'title': texts[0], 'content': texts[1:]})
    return slides


def main(source_dir, output_file, sql_file=None):
    root = Path(source_dir)
    docs = []
    categories = {
        'Android高级面试题大全_300题详解.docx': ('Android', '300 题详解', 'system'),
        'Android高级面试高频60题_冲刺版.pptx': ('Android', '高频 60 题冲刺', 'bolt'),
        'Android高级开发工程师_学习与晋升计划_2026.docx': ('职业成长', '学习与晋升计划', 'route'),
        '主流AI工具与技能使用大全_WorkBuddy_Codex_模型排名_2026.docx': ('AI 工具', 'AI 工具与技能', 'spark'),
        '健康作息饮食与运动计划_脂肪肝与甲状腺结节注意事项_2026.docx': ('健康', '作息饮食与运动', 'heart'),
        '原发性胆汁性胆管炎_PBC代偿期治疗调养与肝移植就医指南_2026.docx': ('健康', 'PBC 治疗与就医指南', 'medical'),
    }
    for path in sorted(root.iterdir()):
        if path.name not in categories:
            continue
        category, short_title, icon = categories[path.name]
        if path.suffix.lower() == '.docx':
            content = extract_docx(path)
            kind = 'document'
            count = sum(1 for block in content if block['type'] not in ('table',))
        else:
            content = extract_pptx(path)
            kind = 'slides'
            count = len(content)
        docs.append({
            'id': re.sub(r'[^a-z0-9]+', '-', path.stem.lower()).strip('-') or f'doc-{len(docs)+1}',
            'title': short_title,
            'sourceName': path.name,
            'category': category,
            'icon': icon,
            'kind': kind,
            'count': count,
            'content': content,
        })
    Path(output_file).parent.mkdir(parents=True, exist_ok=True)
    Path(output_file).write_text('export default ' + json.dumps(docs, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    if sql_file:
        owner_email = '157338342@qq.com'
        statements = [f"""create table if not exists public.private_library_documents (
  id text primary key,
  title text not null,
  source_name text not null,
  category text not null,
  icon text not null,
  kind text not null check (kind in ('document', 'slides')),
  content_count integer not null default 0,
  content jsonb not null,
  updated_at timestamptz not null default now()
);

alter table public.private_library_documents enable row level security;
drop policy if exists "private_library_owner_read" on public.private_library_documents;
create policy "private_library_owner_read" on public.private_library_documents
for select to authenticated
using (lower(coalesce(auth.jwt() ->> 'email', '')) = '{owner_email}');

revoke all on public.private_library_documents from anon;
grant select on public.private_library_documents to authenticated;
"""]
        for doc in docs:
            content = json.dumps(doc['content'], ensure_ascii=False, separators=(',', ':')).replace("'", "''")
            values = [doc['id'], doc['title'], doc['sourceName'], doc['category'], doc['icon'], doc['kind']]
            values = [value.replace("'", "''") for value in values]
            statements.append(
                "insert into public.private_library_documents (id,title,source_name,category,icon,kind,content_count,content) values "
                f"('{values[0]}','{values[1]}','{values[2]}','{values[3]}','{values[4]}','{values[5]}',{doc['count']},'{content}'::jsonb) "
                "on conflict (id) do update set title=excluded.title,source_name=excluded.source_name,category=excluded.category,"
                "icon=excluded.icon,kind=excluded.kind,content_count=excluded.content_count,content=excluded.content,updated_at=now();\n"
            )
        Path(sql_file).write_text('\n'.join(statements), encoding='utf-8')
    for doc in docs:
        print(f"{doc['sourceName']}: {doc['kind']} {doc['count']}")


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
