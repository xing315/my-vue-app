from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

OUTPUT = "项目结构审计与优化说明.docx"
BLUE = "2E74B5"; DARK = "1F4D78"; LIGHT = "F2F4F7"; GREEN = "174F42"

BODY_FONT = "Arial Unicode MS"


def font(run, name=BODY_FONT, size=11, bold=False, color=None):
    run.font.name=name; run.font.size=Pt(size); run.font.bold=bold
    fonts=run._element.get_or_add_rPr().rFonts
    for key in ("ascii","hAnsi","eastAsia","cs"): fonts.set(qn(f"w:{key}"), name)
    if color: run.font.color.rgb=RGBColor.from_string(color)

def shade(cell, fill):
    tcPr=cell._tc.get_or_add_tcPr(); shd=tcPr.find(qn("w:shd")) or OxmlElement("w:shd")
    shd.set(qn("w:fill"),fill)
    if shd.getparent() is None: tcPr.append(shd)

def margins(cell):
    tcPr=cell._tc.get_or_add_tcPr(); node=tcPr.first_child_found_in("w:tcMar") or OxmlElement("w:tcMar")
    for side in ("top","bottom","start","end"):
        item=node.find(qn(f"w:{side}")) or OxmlElement(f"w:{side}"); item.set(qn("w:w"),"120" if side in ("start","end") else "80"); item.set(qn("w:type"),"dxa")
        if item.getparent() is None: node.append(item)
    if node.getparent() is None: tcPr.append(node)

def table(doc, headers, rows, widths):
    t=doc.add_table(rows=1,cols=len(headers)); t.alignment=WD_TABLE_ALIGNMENT.CENTER; t.autofit=False; t.style="Table Grid"
    for i,h in enumerate(headers):
        c=t.rows[0].cells[i]; c.width=Inches(widths[i]); shade(c,LIGHT); margins(c); c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p=c.paragraphs[0]; p.alignment=WD_ALIGN_PARAGRAPH.CENTER; font(p.add_run(h),size=9,bold=True,color=DARK)
    for row in rows:
        cells=t.add_row().cells
        for i,value in enumerate(row):
            cells[i].width=Inches(widths[i]); margins(cells[i]); cells[i].vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p=cells[i].paragraphs[0]; p.alignment=WD_ALIGN_PARAGRAPH.CENTER if i==0 else WD_ALIGN_PARAGRAPH.LEFT; font(p.add_run(str(value)),size=9)
    doc.add_paragraph().paragraph_format.space_after=Pt(0)
    return t

def bullet(doc, text):
    p=doc.add_paragraph(style="List Bullet"); p.paragraph_format.left_indent=Inches(.5); p.paragraph_format.first_line_indent=Inches(-.25); p.paragraph_format.space_after=Pt(4); p.paragraph_format.line_spacing=1.08
    font(p.add_run(text), size=10.5)

doc=Document(); sec=doc.sections[0]
sec.page_width=Inches(8.5); sec.page_height=Inches(11); sec.top_margin=sec.bottom_margin=sec.left_margin=sec.right_margin=Inches(1)
sec.header_distance=sec.footer_distance=Inches(.492)

styles=doc.styles
normal=styles["Normal"]; normal.font.name=BODY_FONT; normal.font.size=Pt(11)
for key in ("ascii","hAnsi","eastAsia","cs"): normal._element.rPr.rFonts.set(qn(f"w:{key}"),BODY_FONT)
normal.paragraph_format.space_after=Pt(6); normal.paragraph_format.line_spacing=1.1
for name,size,before,after,color in [("Heading 1",16,16,8,BLUE),("Heading 2",13,12,6,BLUE),("Heading 3",12,8,4,DARK)]:
    s=styles[name]; s.font.name=BODY_FONT; s.font.size=Pt(size); s.font.bold=True; s.font.color.rgb=RGBColor.from_string(color)
    for key in ("ascii","hAnsi","eastAsia","cs"): s._element.rPr.rFonts.set(qn(f"w:{key}"),BODY_FONT)
    s.paragraph_format.space_before=Pt(before); s.paragraph_format.space_after=Pt(after); s.paragraph_format.keep_with_next=True

header=sec.header.paragraphs[0]; header.alignment=WD_ALIGN_PARAGRAPH.RIGHT; font(header.add_run("ZHANG SPACE  ·  PROJECT QUALITY AUDIT"),size=8,color="66736F")
footer=sec.footer.paragraphs[0]; footer.alignment=WD_ALIGN_PARAGRAPH.CENTER; font(footer.add_run("项目结构审计与优化说明  |  2026-09-01"),size=8,color="66736F")

p=doc.add_paragraph(); p.paragraph_format.space_after=Pt(10); font(p.add_run("PROJECT QUALITY AUDIT"),size=10,bold=True,color=GREEN)
p=doc.add_paragraph(); p.paragraph_format.space_after=Pt(8); font(p.add_run("项目结构审计与优化说明"),size=25,bold=True,color="16201D")
p=doc.add_paragraph(); p.paragraph_format.space_after=Pt(20); font(p.add_run("Zhang Space / A 股量化投研与个人数字空间"),size=12,color="66736F")
table(doc,["项目","内容"],[("完成日期","2026-09-01"),("优化方向","安全、可靠性、可维护性、可验证性"),("交付基线","Vue Router + Supabase RLS + Vitest + FastAPI/Pytest"),("投资边界","只做研究辅助，不连接券商，不执行交易")],[1.6,4.9])

doc.add_heading("1. 执行摘要",level=1)
doc.add_paragraph("项目已经形成 Vue 前端、FastAPI 量化服务、本地 DuckDB/Parquet 与 Supabase 云端业务层协作的完整系统。本轮没有继续增加大型业务能力，而是对权限、路由、数据契约、同步机制、测试入口和维护材料进行了系统收口。")
table(doc,["风险等级","主要发现","处理结果"],[
    ("高","所有者权限依赖前端邮箱常量","改为 app_metadata.role=owner，RLS 与路由统一校验"),
    ("高","认证及记账页面输出用户、会话和 Token 信息","移除敏感日志与额外用户对象缓存"),
    ("高","特权 RPC 可能继承默认 PUBLIC 执行权限","增量迁移显式撤销并按实际角色授权"),
    ("中","手写 History API 导航难以维护","引入 Vue Router、深链和路由守卫"),
    ("中","本机交易日记合并可能重复写入","增加 client_record_id 幂等键"),
    ("中","前端没有自动化测试","引入 Vitest 并建立根目录统一测试命令"),
],[.8,2.45,3.25])

doc.add_heading("2. 系统结构与边界",level=1)
for text in [
    "浏览器层：Vue 3、Vue Router、Supabase JavaScript SDK，负责页面、身份状态和用户交互。",
    "本地服务层：FastAPI 提供量化看板、选股、个股详情、回测、因子与流水线状态。",
    "本地数据层：DuckDB 保存结构化评分及运行记录，Parquet 保存历史行情，JSON 保存正式快照。",
    "云端业务层：Supabase Auth、Postgres、RLS、Storage 与 Edge Functions。",
    "正式数据降级顺序：本地正式 API、Supabase 正式快照、带醒目标记的演示数据。",
]: bullet(doc,text)
doc.add_paragraph("量化模块已接入交易复盘、研究笔记、预警中心、组合风险、回测历史和流水线状态。Quant.vue 仍承担共享状态，但复杂视图已逐步下沉到独立组件；后续应继续渐进拆分。")

doc.add_heading("3. 核心修改",level=1)
doc.add_heading("3.1 路由与身份",level=2)
for text in [
    "建立首页、博客、资讯、量化、会员、App 观测、工具、私人资料库、记账和认证的真实 URL。",
    "股票详情使用 /quant/stocks/:symbol 深链，不再依赖 sessionStorage。",
    "会员与记账要求登录；App 观测和私人资料库要求 owner 角色。",
    "登录 redirect 只接受站内绝对路径，拒绝外部 URL 和 //host 开放跳转。",
]: bullet(doc,text)
doc.add_heading("3.2 Supabase 安全",level=2)
for text in [
    "新增 20260901083627_trusted_owner_and_rpc_hardening.sql 增量迁移，不修改历史迁移。",
    "owner-only RLS 读取不可由普通用户修改的 app_metadata.role。",
    "用户数据继续通过 auth.uid() = user_id 隔离。",
    "服务角色 RPC 与登录用户 RPC 分开授权，显式撤销 PUBLIC 和 anon 权限。",
]: bullet(doc,text)
doc.add_heading("3.3 数据可靠性",level=2)
for text in [
    "看板响应统一提供 asOfDate、liveQuoteTime、dataMode 和 modelVersion。",
    "HTTP 错误保留兼容 detail，并提供 error.code、message 和 retryable。",
    "演示快照禁止启动回测；盘中报价失败显示可恢复提示。",
    "交易日记使用浏览器 UUID 作为 client_record_id，避免重复同步。",
]: bullet(doc,text)

doc.add_heading("4. 部署与配置",level=1)
doc.add_heading("4.1 前端环境",level=2)
doc.add_paragraph("复制 .env.example 为 .env，配置 VITE_SUPABASE_URL 与 VITE_SUPABASE_PUBLISHABLE_KEY。旧的 VITE_SUPABASE_ANON_KEY 暂时兼容。Service Role 和第三方 Secret 不得使用 VITE_ 前缀。")
doc.add_heading("4.2 owner 角色",level=2)
doc.add_paragraph('通过 Supabase Dashboard 或可信服务端把所有者账户 raw_app_meta_data 设置为 {"role":"owner"}。修改后退出并重新登录或刷新 Session。授权数据不能写入 user_metadata。')
doc.add_heading("4.3 数据库与 SPA",level=2)
for text in [
    "执行 npx supabase link --project-ref YOUR_PROJECT_REF，然后执行 npx supabase db push。",
    "部署后分别以 anon、普通 authenticated、owner 和 service role 验证权限矩阵。",
    "生产静态服务器必须将未知前端路径回退到 /index.html，保证深链刷新可用。",
]: bullet(doc,text)

acceptance_heading = doc.add_heading("5. 验收结果",level=1)
acceptance_heading.paragraph_format.page_break_before = True
table(doc,["检查项","结果","说明"],[
    ("前端单元测试","通过","2 个测试文件，5 项测试"),
    ("Python 测试","通过","26 项测试"),
    ("生产构建","通过","Vite 构建完成"),
    ("代码差异检查","通过","git diff --check 无错误"),
    ("桌面浏览器冒烟","通过","首页、股票深链、登录守卫无控制台错误"),
    ("移动端冒烟","通过","390 x 844 下菜单和核心内容可用"),
    ("线上 Supabase 权限矩阵","待部署","本轮未直接修改线上数据库"),
],[1.35,.85,4.3])

doc.add_heading("6. 已知限制与风险",level=1)
doc.add_paragraph("线上迁移和四角色权限矩阵仍需部署后验证；npm 审计报告 7 个依赖漏洞（1 low、6 high），本轮未执行可能升级主版本的强制修复；完整登录态冒烟仍依赖可用测试账户。")
doc.add_paragraph("Quant.vue 仍承担较多共享状态；组合风险当前是集中度和线性历史风险近似，不是包含相关矩阵的精确 VaR。")

doc.add_heading("7. 后续维护清单",level=1)
doc.add_paragraph("数据库变更始终创建新迁移；权限变更后刷新 JWT，再测试 anon、普通用户、owner 和 service role；新增接口保持统一元数据和错误结构。")
doc.add_paragraph("新增页面补齐真实路由、刷新、深链和权限测试；模型参数调整保留版本、参数指纹和回测对比；每次交付至少执行 npm run test:all 与 git diff --check。")

doc.save(OUTPUT)
