from flask import Flask, request, jsonify, render_template_string, send_file
import os, json, uuid, threading, webbrowser, math, traceback
import pandas as pd
from io import BytesIO

# --- THAY ĐỔI 1: Import thư viện của Groq ---
try:
    import groq
except ImportError:
    groq = None


app = Flask(__name__)

# ---------------- Configuration ----------------
DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)
INDEX_FILE = os.path.join(DATA_DIR, "lists_index.json")

# --- THAY ĐỔI 2: Cấu hình AI cho Groq ---
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.1-8b-instant") #Sử dụng model mặc định của Groq

groq_client = None
if groq and GROQ_API_KEY:
    groq_client = groq.Groq(api_key=GROQ_API_KEY)

# ---------------- Helpers ----------------
def ensure_index():
    if not os.path.exists(INDEX_FILE):
        with open(INDEX_FILE, "w", encoding="utf-8") as f:
            json.dump([], f, ensure_ascii=False)

def load_index():
    ensure_index()
    try:
        with open(INDEX_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def save_index(arr):
    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(arr, f, ensure_ascii=False, indent=2)

def safe_name(name):
    """Tránh ký tự lạ trong tên file"""
    return "".join(c if c.isalnum() or c in (" ", "_", "-") else "_" for c in name).strip()

def list_file(name):
    return os.path.join(DATA_DIR, safe_name(name) + ".json")

def load_list(name):
    path = list_file(name)
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def save_list(name, arr):
    path = list_file(name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(arr, f, ensure_ascii=False, indent=2)

# ----------------------------------------------------
# ⬇️ CẬP NHẬT 1: Thay thế hàm compute_basic_stats để thêm 'gender'
# ----------------------------------------------------
def compute_basic_stats(arr):
    """Return total, subject_counts, class_counts, gender_counts (lists of tuples)"""
    total = len(arr)
    subj = {}
    cls = {}
    gen = {} # <-- THÊM MỚI
    
    for s in arr:
        key_m = (s.get("mon") or "").strip() or "Chưa có"
        key_l = (s.get("lop") or "").strip() or "Chưa có"
        key_g = (s.get("gender") or "").strip() or "Chưa có" # <-- THÊM MỚI
        
        subj[key_m] = subj.get(key_m, 0) + 1
        cls[key_l] = cls.get(key_l, 0) + 1
        gen[key_g] = gen.get(key_g, 0) + 1 # <-- THÊM MỚI
        
    # sort desc
    subj_sorted = sorted(subj.items(), key=lambda x: -x[1])
    cls_sorted = sorted(cls.items(), key=lambda x: -x[1])
    gen_sorted = sorted(gen.items(), key=lambda x: -x[1]) # <-- THÊM MỚI
    
    return {
        "total": total, 
        "subjects": subj_sorted, 
        "classes": cls_sorted, 
        "genders": gen_sorted # <-- THÊM MỚI
    }
# ----------------------------------------------------


# ----------------- Frontend (HTML/JS) -----------------
# We use render_template_string to keep everything in one file
@app.route("/")
def index():
    # Phần HTML/JS không thay đổi, chỉ đổi title
    return render_template_string("""
<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Quản lý học sinh</title>

<script src="https://cdn.jsdelivr.net/npm/chart.js@3.9.1/dist/chart.min.js"></script>

<style>
:root{
  --access-red: #A4373A;
  --access-red-dark: #7d2b2e;
  --bg: #f6f6f6;
  --card: #ffffff;
  --muted: #6b6b6b;
  --accent: #f4b1b3;
}
*{box-sizing:border-box}
body{font-family: "Segoe UI", Roboto, Arial, sans-serif;background:var(--bg);color:#222;margin:0;padding:0}
header{background:linear-gradient(90deg,var(--access-red),var(--access-red-dark));color:#fff;padding:14px 18px;box-shadow:0 6px 24px rgba(0,0,0,0.08)}
header h1{margin:0;font-size:18px;display:flex;align-items:center;gap:10px}
.container{max-width:1150px;margin:18px auto;padding:16px}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.card{background:var(--card);border-radius:10px;padding:12px;box-shadow:0 10px 30px rgba(0,0,0,0.04)}
.btn{background:var(--access-red);color:#fff;border:none;padding:9px 12px;border-radius:8px;cursor:pointer;font-weight:600}
.btn.light{background:#fff;color:var(--access-red);border:1px solid #eee;padding:8px 10px}
.input{padding:9px 10px;border-radius:8px;border:1px solid #e9e9e9}
.small{font-size:13px;color:var(--muted)}
.dropdown{position:relative;display:inline-block}
.dropdown-content{display:none;position:absolute;left:0;top:48px;background:var(--card);min-width:320px;border-radius:10px;padding:10px;border:1px solid #eee;box-shadow:0 10px 36px rgba(0,0,0,0.08);z-index:200}
.lists-row{display:flex;justify-content:space-between;align-items:center;padding:8px;border-bottom:1px solid #f3f3f3}
.lists-row b{cursor:pointer;color:var(--access-red)}
.table{width:100%;border-collapse:collapse;margin-top:12px;background:var(--card);border-radius:10px;overflow:hidden;box-shadow:0 12px 30px rgba(0,0,0,0.04)}
.table th,.table td{padding:12px;border-bottom:1px solid #fafafa;text-align:left}
.table th{background:var(--access-red);color:#fff;font-weight:700}
.table tr:nth-child(even){background:#fbfbfb}
.actions button{margin-right:8px}
.chart-row{display:flex;gap:12px;margin-top:12px;flex-wrap:wrap}
.chart-box{background:var(--card);padding:12px;border-radius:10px;border:1px solid #f1f1f1;min-width:260px;flex:1 1 340px;display:flex;flex-direction:column;height:360px}
.chart-title{font-weight:700;margin-bottom:8px;color:var(--access-red)}
.modal{display:none;position:fixed;left:0;top:0;right:0;bottom:0;background:rgba(11,11,11,0.45);align-items:center;justify-content:center;z-index:500}
.dialog{width:420px;background:var(--card);border-radius:12px;padding:18px;box-shadow:0 24px 80px rgba(0,0,0,0.35)}
.field{margin-bottom:10px}
.badge{background:var(--access-red-dark);color:#fff;padding:6px 10px;border-radius:999px;font-weight:700}

/* Chat widget */
.chat-widget { position: fixed; right: 18px; bottom: 18px; width: 360px; max-width:calc(100% - 36px); z-index:800; }
.chat-toggle { background:var(--access-red); color:white; padding:10px 12px; border-radius:10px; cursor:pointer; box-shadow:0 6px 18px rgba(0,0,0,0.15); font-weight:700; }
.chat-panel { display:none; background:var(--card); border-radius:12px; box-shadow:0 20px 60px rgba(0,0,0,0.25); overflow:hidden; margin-top:8px }
.chat-header { background:linear-gradient(90deg,var(--access-red),var(--access-red-dark)); color:white; padding:10px; font-weight:700; }
.chat-body { padding:10px; max-height:280px; overflow:auto; }
.chat-input { display:flex; gap:8px; padding:10px; border-top:1px solid #f3f3f3; }
.chat-input textarea { flex:1; resize:none; padding:8px; border-radius:8px; border:1px solid #eee; min-height:40px; }
.chat-msg { margin-bottom:8px; }
.chat-msg.user { text-align:right; }
.chat-msg .bubble { display:inline-block; padding:8px 10px; border-radius:12px; max-width:85%; }
.chat-msg.user .bubble { background:var(--access-red); color:white; }
.chat-msg.ai .bubble { background:#f3f3f3; color:#222; }

@media(max-width:900px){
  .row{flex-direction:column;align-items:stretch}
  .chart-box{min-width:100%;height:320px}
  .chat-widget{ left: 12px; right: 12px; bottom: 12px; width:auto; }
}
</style>
</head>
<body>
<header>
  <h1>📘 Quản lý học sinh</h1>
</header>

<div class="container">
  <div class="row" style="align-items:flex-start">
    <div class="dropdown">
      <button id="listsBtn" class="btn">☰ Danh sách</button>
      <div id="listsMenu" class="dropdown-content">
        <div style="display:flex;gap:8px;margin-bottom:10px">
          <input id="searchList" class="input" placeholder="🔎 Tìm danh sách..." style="flex:1">
          <button id="refreshLists" class="btn light">↻</button>
        </div>
        <div style="display:flex;gap:8px;margin-bottom:10px">
          <input id="newListName" class="input" placeholder="Tên danh sách mới" style="flex:1">
          <button id="createListBtn" class="btn">+ Tạo</button>
        </div>
        <div id="listsContainer" style="max-height:260px;overflow:auto"></div>
        <div class="small" style="margin-top:8px">Bấm tên để chọn • ✏ đổi tên • 🗑 xóa</div>
      </div>
    </div>

    <div style="margin-left:auto;display:flex;gap:8px;align-items:center">
      <button id="backupBtn" class="btn light">💾 Backup</button>
      <input id="restoreFile" type="file" style="display:none">
      <button id="restoreBtn" class="btn light">⤴ Restore</button>
      <div class="small" style="margin-left:12px">Danh sách: <b id="currentList">Chưa chọn</b></div>
      <div id="countBadge" class="badge">0</div>
    </div>
  </div>

  <div id="uploadArea" style="display:none;margin-top:12px">
    <form id="uploadForm" style="display:flex;gap:8px;align-items:center">
      <input id="fileInput" type="file" accept=".csv,.xlsx">
      <button class="btn light" type="submit">📤 Tải lên</button>
      <button id="downloadXlsx" class="btn light" type="button">📥 Xuất Excel</button>
      <button id="downloadCsv" class="btn light" type="button">📥 Xuất CSV</button>
    </form>
  </div>

  <div class="row" style="margin-top:12px;align-items:center">
    <button id="addBtn" class="btn">+ Thêm học sinh</button>
    <input id="searchStudent" class="input" placeholder="🔎 Tìm kiếm" style="flex:1">
    <select id="filterClass" class="input"><option value="">-- Lớp --</option></select>
    <select id="filterSubject" class="input"><option value="">-- Môn --</option></select>
    <select id="filterGender" class="input"><option value="">-- Giới tính --</option></select>
  </div>

  <table class="table">
    <thead>
      <tr>
        <th style="width:48px">#</th>
        <th style="width:170px">CCCD</th>
        <th>Họ và tên</th>
        <th style="width:130px">Lớp</th>
        <th style="width:120px">Giới tính</th>
        <th style="width:160px">Môn học</th>
        <th style="width:190px"></th>
      </tr>
    </thead>
    <tbody id="studentsTbody"></tbody>
  </table>

  <h3 style="margin-top:18px">📊 Thống kê</h3>
  <div style="display:flex;gap:8px;align-items:center">
    <button id="statSubjectBtn" class="btn light">Theo môn</button>
    <button id="statClassBtn" class="btn light">Theo lớp</button>
    <button id="aiCommentBtn" class="btn light">🧠 Nhận xét AI</button>
    <select id="classChooser" class="input" style="display:none"></select>
  </div>

  <div class="chart-row">
    <div class="chart-box">
      <div class="chart-title">Biểu đồ cột</div>
      <canvas id="barChart" style="flex:1"></canvas>
    </div>
    <div class="chart-box">
      <div class="chart-title">Biểu đồ tròn</div>
      <canvas id="pieChart" style="flex:1"></canvas>
    </div>
  </div>
</div>

<div id="modal" class="modal">
  <div class="dialog">
    <h3 id="modalTitle">Thêm học sinh</h3>
    <div style="margin-top:8px">
      <div class="field"><input id="m_cccd" class="input" placeholder="CCCD (tuỳ chọn)"></div>
      <div class="field"><input id="m_hocsinh" class="input" placeholder="Họ và tên"></div>
      <div class="field"><input id="m_lop" class="input" placeholder="Lớp"></div>
      <div class="field">
        <select id="m_gender" class="input">
          <option value="">-- Giới tính --</option>
          <option value="Nam">Nam</option>
          <option value="Nữ">Nữ</option>
          <option value="Khác">Khác</option>
        </select>
      </div>
      <div class="field"><input id="m_mon" class="input" placeholder="Môn học"></div>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:6px">
        <button id="cancelModal" class="btn light">Hủy</button>
        <button id="saveModal" class="btn">Lưu</button>
      </div>
    </div>
  </div>
</div>

<div class="chat-widget">
  <div class="chat-toggle" id="chatToggle">AI chat</div>
  <div class="chat-panel" id="chatPanel">
    <div class="chat-header">AI Chat — Hỏi thống kê / nhận xét</div>
    <div class="chat-body" id="chatBody"></div>
    <div class="chat-input">
      <textarea id="chatInput" placeholder="Hỏi ví dụ: 'Tổng học sinh, top môn, top lớp'"></textarea>
      <button id="chatSend" class="btn">Gửi</button>
    </div>
  </div>
</div>

<script>
/* Toàn bộ phần Javascript không thay đổi */
/* ================= API mapping ================= */
const API = {
  lists: '/lists',
  create: '/lists/create',
  delete: '/lists/delete',
  rename: '/lists/rename',
  upload: name => `/${encodeURIComponent(name)}/upload`,
  downloadXlsx: name => `/${encodeURIComponent(name)}/download/xlsx`,
  downloadCsv: name => `/${encodeURIComponent(name)}/download/csv`,
  students: name => `/${encodeURIComponent(name)}/list`,
  add: name => `/${encodeURIComponent(name)}/add`,
  update: name => `/${encodeURIComponent(name)}/update`,
  deleteStudent: name => `/${encodeURIComponent(name)}/delete_student`,
  statsSubject: name => `/${encodeURIComponent(name)}/stats/subject`,
  statsClass: name => `/${encodeURIComponent(name)}/stats/class`,
  statsClassDetail: (name, cls) => `/${encodeURIComponent(name)}/stats/class/${encodeURIComponent(cls)}`,
  backup: '/backup',
  restore: '/restore',
  aiChat: '/ai/chatbot',
  aiComment: '/ai/comment',
  aiClean: '/ai/clean'
};

/* ================ State ================ */
let currentList = null;
let cache = {};
let editingId = null;
let barChart = null, pieChart = null;

/* ================ DOM refs ================ */
const listsBtn = document.getElementById('listsBtn');
const listsMenu = document.getElementById('listsMenu');
const listsContainer = document.getElementById('listsContainer');
const newListName = document.getElementById('newListName');
const createListBtn = document.getElementById('createListBtn');
const refreshLists = document.getElementById('refreshLists');
const searchList = document.getElementById('searchList');

const backupBtn = document.getElementById('backupBtn');
const restoreBtn = document.getElementById('restoreBtn');
const restoreFile = document.getElementById('restoreFile');

const currentListEl = document.getElementById('currentList');
const countBadge = document.getElementById('countBadge');
const uploadArea = document.getElementById('uploadArea');
const uploadForm = document.getElementById('uploadForm');
const fileInput = document.getElementById('fileInput');
const downloadXlsxBtn = document.getElementById('downloadXlsx');
const downloadCsvBtn = document.getElementById('downloadCsv');

const addBtn = document.getElementById('addBtn');
const modal = document.getElementById('modal');
const modalTitle = document.getElementById('modalTitle');
const m_cccd = document.getElementById('m_cccd');
const m_hocsinh = document.getElementById('m_hocsinh');
const m_lop = document.getElementById('m_lop');
const m_gender = document.getElementById('m_gender');
const m_mon = document.getElementById('m_mon');
const cancelModal = document.getElementById('cancelModal');
const saveModal = document.getElementById('saveModal');

const searchStudent = document.getElementById('searchStudent');
const filterClass = document.getElementById('filterClass');
const filterSubject = document.getElementById('filterSubject');
const filterGender = document.getElementById('filterGender');
const studentsTbody = document.getElementById('studentsTbody');

const statSubjectBtn = document.getElementById('statSubjectBtn');
const statClassBtn = document.getElementById('statClassBtn');
const aiCommentBtn = document.getElementById('aiCommentBtn');
const classChooser = document.getElementById('classChooser');

/* Chat UI */
const chatToggle = document.getElementById('chatToggle');
const chatPanel = document.getElementById('chatPanel');
const chatBody = document.getElementById('chatBody');
const chatInput = document.getElementById('chatInput');
const chatSend = document.getElementById('chatSend');

chatToggle.addEventListener('click', ()=> {
  chatPanel.style.display = chatPanel.style.display==='block' ? 'none' : 'block';
});

/* ================ Events ================ */
listsBtn.addEventListener('click', ()=> {
  listsMenu.style.display = listsMenu.style.display==='block' ? 'none' : 'block';
  loadLists();
});
refreshLists.addEventListener('click', loadLists);
searchList.addEventListener('input', filterLists);

createListBtn.addEventListener('click', createList);
backupBtn.addEventListener('click', ()=> { window.location = API.backup; });
restoreBtn.addEventListener('click', ()=> restoreFile.click());
restoreFile.addEventListener('change', ()=> doRestore(restoreFile.files));

addBtn.addEventListener('click', openAddModal);
cancelModal.addEventListener('click', closeModal);
saveModal.addEventListener('click', saveStudent);

uploadForm.addEventListener('submit', uploadHandler);
downloadXlsxBtn.addEventListener('click', ()=> { if(!currentList) return alert('Chưa chọn danh sách'); window.location = API.downloadXlsx(currentList); });
downloadCsvBtn.addEventListener('click', ()=> { if(!currentList) return alert('Chưa chọn danh sách'); window.location = API.downloadCsv(currentList); });

searchStudent.addEventListener('input', renderStudents);
filterClass.addEventListener('change', renderStudents);
filterSubject.addEventListener('change', renderStudents);
filterGender.addEventListener('change', renderStudents);

statSubjectBtn.addEventListener('click', async ()=> {
  if(!currentList) return alert('Chưa chọn danh sách');
  const res = await fetch(API.statsSubject(currentList));
  const map = await res.json();
  const labels = Object.keys(map);
  const values = labels.map(k => map[k]);
  renderCharts(labels, values, 'Thống kê môn học');
  classChooser.style.display = 'none';
});

statClassBtn.addEventListener('click', async ()=> {
  if(!currentList) return alert('Chưa chọn danh sách');
  const res = await fetch(API.statsClass(currentList));
  const map = await res.json();
  classChooser.innerHTML = '';
  Object.keys(map).forEach(c => {
    const opt = document.createElement('option'); opt.value = c; opt.textContent = `${c} (${map[c]})`;
    classChooser.appendChild(opt);
  });
  classChooser.style.display = 'inline';
  if(classChooser.options.length) loadClassDetail(classChooser.value);
});
classChooser.addEventListener('change', ()=> loadClassDetail(classChooser.value));

aiCommentBtn.addEventListener('click', async ()=>{
  if(!currentList) return alert('Chưa chọn danh sách');
  aiCommentBtn.disabled = true;
  aiCommentBtn.textContent = 'Đang gọi AI...';
  try{
    const res = await fetch(API.aiComment + '?list=' + encodeURIComponent(currentList));
    const j = await res.json();
    if(j.error) alert('AI lỗi: ' + j.error);
    else alert('Nhận xét AI:\\n\\n' + j.result);
  }catch(e){ alert('Lỗi gọi AI'); }
  aiCommentBtn.disabled = false;
  aiCommentBtn.textContent = '🧠 Nhận xét AI';
});

/* Chat send */
chatSend.addEventListener('click', async ()=>{
  const q = (chatInput.value||'').trim();
  if(!q) return;
  appendChat('user', q);
  chatInput.value = '';
  appendChat('ai', 'Đang suy nghĩ...');
  try{
    const body = { question: q, list: currentList || '' };
    const res = await fetch(API.aiChat, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body) });
    const j = await res.json();
    // remove last temporary AI "Đang suy nghĩ..."
    const lastAi = Array.from(chatBody.children).reverse().find(n=>n.classList.contains('ai') && n.textContent.includes('Đang suy nghĩ'));
    if(lastAi) lastAi.remove();
    if(j.error) appendChat('ai', 'AI lỗi: ' + j.error);
    else appendChat('ai', j.result);
  }catch(e){
    appendChat('ai', 'Lỗi gọi AI');
  }
  // scroll
  chatBody.scrollTop = chatBody.scrollHeight;
});

function appendChat(kind, text){
  const div = document.createElement('div');
  div.className = 'chat-msg ' + kind;
  div.innerHTML = `<div class="bubble">${escapeHtml(text)}</div>`;
  chatBody.appendChild(div);
  chatBody.scrollTop = chatBody.scrollHeight;
}

/* ================ Functions: Lists ================ */
async function loadLists(){
  try{
    const res = await fetch(API.lists);
    const arr = await res.json();
    listsContainer.innerHTML = '';
    arr.forEach(name => {
      const div = document.createElement('div');
      div.className = 'lists-row';
      div.innerHTML = `<div style="display:flex;gap:8px;align-items:center"><b class="list-name">${escapeHtml(name)}</b></div>
        <div><button class="btn light" data-rename="${escapeHtml(name)}">✏</button> <button class="btn light" data-del="${escapeHtml(name)}">🗑</button></div>`;
      listsContainer.appendChild(div);
      div.querySelector('.list-name').addEventListener('click', ()=> chooseList(name));
      div.querySelector('[data-rename]').addEventListener('click', ()=> renameList(name));
      div.querySelector('[data-del]').addEventListener('click', ()=> deleteList(name));
    });
    filterLists();
  }catch(e){ console.error(e); alert('Lỗi load danh sách'); }
}

function filterLists(){
  const q = (searchList.value||'').toLowerCase();
  Array.from(listsContainer.children).forEach(ch => {
    ch.style.display = ch.innerText.toLowerCase().includes(q) ? '' : 'none';
  });
}

async function createList(){
  const name = (newListName.value||'').trim();
  if(!name) return alert('Nhập tên danh sách');
  const res = await fetch(API.create, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({name}) });
  const j = await res.json();
  if(j.error) return alert(j.error);
  newListName.value = '';
  await loadLists();
}

async function renameList(oldName){
  const newName = prompt('Tên mới:', oldName);
  if(!newName || newName===oldName) return;
  const res = await fetch(API.rename, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({old: oldName, new: newName}) });
  const j = await res.json();
  if(j.error) return alert(j.error);
  if(currentList===oldName) currentList=newName;
  await loadLists();
  if(currentList) chooseList(currentList);
}

async function deleteList(name){
  if(!confirm('Xóa danh sách "'+name+'"?')) return;
  await fetch(API.delete, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({name}) });
  if(currentList===name){ currentList=null; currentListEl.textContent='Chưa chọn'; uploadArea.style.display='none'; studentsTbody.innerHTML=''; }
  await loadLists();
}

async function chooseList(name){
  currentList = name;
  currentListEl.textContent = name;
  uploadArea.style.display = 'block';
  await loadStudents(name);
  listsMenu.style.display = 'none';
}

/* ================ Functions: Students ================ */
async function loadStudents(name){
  if(!name) return;
  const res = await fetch(API.students(name));
  const arr = await res.json();
  cache[name] = arr || [];
  populateFilters(arr);
  renderStudents();
  countBadge.textContent = (arr||[]).length;
}

function populateFilters(arr){
  const setC = new Set(), setM = new Set(), setG = new Set();
  (arr||[]).forEach(s => {
    if(s.lop) setC.add(s.lop);
    if(s.mon) setM.add(s.mon);
    if(s.gender) setG.add(s.gender);
  });
  filterClass.innerHTML = '<option value="">-- Lớp --</option>';
  Array.from(setC).sort().forEach(c => { const o = document.createElement('option'); o.value=c; o.textContent=c; filterClass.appendChild(o); });
  filterSubject.innerHTML = '<option value="">-- Môn --</option>';
  Array.from(setM).sort().forEach(m => { const o = document.createElement('option'); o.value=m; o.textContent=m; filterSubject.appendChild(o); });
  filterGender.innerHTML = '<option value="">-- Giới tính --</option>';
  Array.from(setG).sort().forEach(g => { const o = document.createElement('option'); o.value=g; o.textContent=g; filterGender.appendChild(o); });
}

function renderStudents(){
  studentsTbody.innerHTML = '';
  if(!currentList) return;
  const arr = cache[currentList] || [];
  const q = (searchStudent.value||'').toLowerCase();
  const fc = filterClass.value;
  const fs = filterSubject.value;
  const fg = filterGender.value;
  let i=0;
  arr.forEach(s => {
    if(fc && s.lop !== fc) return;
    if(fs && s.mon !== fs) return;
    if(fg && s.gender !== fg) return;
    if(q && !((s.hocsinh||'').toLowerCase().includes(q) || (s.lop||'').toLowerCase().includes(q) || (s.mon||'').toLowerCase().includes(q) || (s.cccd||'').toLowerCase().includes(q))) return;
    i++;
    const tr = document.createElement('tr');
    tr.innerHTML = `<td style="width:48px">${i}</td>
      <td style="width:170px">${escapeHtml(s.cccd||'')}</td>
      <td>${escapeHtml(s.hocsinh||'')}</td>
      <td style="width:130px">${escapeHtml(s.lop||'')}</td>
      <td style="width:120px">${escapeHtml(s.gender||'')}</td>
      <td style="width:160px">${escapeHtml(s.mon||'')}</td>
      <td class="actions">
        <button class="btn light" data-edit="${s.cccd||s.id||''}">✏</button>
        <button class="btn light" data-delete="${s.cccd||s.id||''}">🗑</button>
      </td>`;
    studentsTbody.appendChild(tr);
    tr.querySelector('[data-edit]').addEventListener('click', ()=> openEdit(s.cccd||s.id));
    tr.querySelector('[data-delete]').addEventListener('click', ()=> deleteStudentConfirm(s.cccd||s.id));
  });
}

/* Modal add/edit */
function openAddModal(){
  editingId = null;
  modalTitle.innerText = 'Thêm học sinh';
  m_cccd.value = '';
  m_hocsinh.value = '';
  m_lop.value = '';
  m_gender.value = '';
  m_mon.value = '';
  modal.style.display = 'flex';
}
function openEdit(id){
  const arr = cache[currentList] || [];
  // find by cccd first, fallback to id
  const st = arr.find(x => (x.get ? x.get("cccd") : x.cccd) === id || (x.get ? x.get("id") : x.id) === id);
  if(!st) return alert('Không tìm thấy học sinh');
  editingId = id;
  modalTitle.innerText = 'Sửa học sinh';
  m_cccd.value = st.cccd || st.id || '';
  m_hocsinh.value = st.hocsinh || '';
  m_lop.value = st.lop || '';
  m_gender.value = st.gender || '';
  m_mon.value = st.mon || '';
  modal.style.display = 'flex';
}
function closeModal(){ modal.style.display = 'none'; editingId = null; }

async function saveStudent(){
  const cccd = (m_cccd.value||'').trim() || editingId || null;
  const hocsinh = (m_hocsinh.value||'').trim();
  const lop = (m_lop.value||'').trim();
  const gender = (m_gender.value||'').trim();
  const mon = (m_mon.value||'').trim();
  if(!hocsinh) return alert('Nhập họ và tên');
  if(!currentList) return alert('Chưa chọn danh sách');

  if(editingId){
    // update: send old.id as editingId; new contains cccd/gender
    await fetch(API.update(currentList), { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ old:{id: editingId}, new:{ id: cccd||editingId, cccd: cccd, hocsinh, lop, gender, mon } }) });
  } else {
    await fetch(API.add(currentList), { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ id: cccd||undefined, cccd: cccd, hocsinh, lop, gender, mon }) });
  }
  await loadStudents(currentList);
  closeModal();
}

function deleteStudentConfirm(id){
  if(!confirm('Xóa học sinh này?')) return;
  deleteStudent(id);
}
async function deleteStudent(id){
  await fetch(API.deleteStudent(currentList), { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ id }) });
  await loadStudents(currentList);
}

/* Upload/Download */
async function uploadHandler(e){
  e.preventDefault();
  if(!currentList) return alert('Chưa chọn danh sách');
  const f = fileInput.files[0];
  if(!f) return alert('Chọn file CSV hoặc Excel');
  const fd = new FormData(); fd.append('file', f);
  const res = await fetch(API.upload(currentList), { method:'POST', body: fd });
  const j = await res.json();
  if(j.error) return alert('Tải lên lỗi: ' + j.error);
  await loadStudents(currentList);
  fileInput.value = '';
  alert('Tải lên thành công');
}

/* Stats: class detail */
async function loadClassDetail(raw){
  if(!currentList) return;
  let classname = raw || '';
  if(classname.indexOf('(') !== -1) classname = classname.split('(')[0].trim();
  const res = await fetch(API.statsClassDetail(currentList, classname));
  const map = await res.json();
  const labels = Object.keys(map);
  const values = labels.map(k => map[k]);
  renderCharts(labels, values, `Lớp ${classname} — Môn yêu thích`);
}

/* ================= Charts rendering =================
   We show percentage in tooltip for both charts.
*/
function renderCharts(labels, values, title){
  const colors = labels.map((_,i)=>`hsl(${(i*47)%360} 68% 56%)`);
  const total = values.reduce((a,b)=>a+(Number(b)||0), 0);

  // Bar chart
  const barCtx = document.getElementById('barChart').getContext('2d');
  if(barChart) barChart.destroy();
  barChart = new Chart(barCtx, {
    type: 'bar',
    data: {
      labels: labels,
      datasets: [{
        label: 'Số lượng',
        data: values,
        backgroundColor: colors,
        borderRadius: 6,
        maxBarThickness: 48
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        title: { display: true, text: title, color: '#333', padding: { bottom: 8 } },
        tooltip: {
          callbacks: {
            label: function(context){
              const val = (context.parsed && context.parsed.y != null) ? context.parsed.y : context.raw;
              return `${context.dataset.label}: ${val}`;
            }
          }
        },
        legend: { display: false }
      },
      scales: {
        y: { beginAtZero: true, ticks: { precision:0 } }
      }
    }
  });

  // Pie chart
  const pieCtx = document.getElementById('pieChart').getContext('2d');
  if(pieChart) pieChart.destroy();
  pieChart = new Chart(pieCtx, {
    type: 'pie',
    data: {
      labels: labels,
      datasets: [{
        data: values,
        backgroundColor: colors,
        hoverOffset: 8
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        title: { display: true, text: title , color: '#333', padding: { bottom: 8 } },
        tooltip: {
          callbacks: {
            label: function(context){
              const val = context.parsed || context.raw || 0;
              const pct = total ? ((val/total*100).toFixed(1)) : '0.0';
              return `${context.label}: ${pct}%`;
            }
          }
        },
        legend: { position: 'bottom', labels: { boxWidth:12, padding:12 } }
      }
    }
  });
}

/* Backup / Restore */
async function doRestore(files){
  if(!files || !files.length) return;
  if(!confirm('Restore sẽ ghi đè index danh sách hiện tại. Tiếp tục?')) return;
  const fd = new FormData(); fd.append('file', files[0]);
  const res = await fetch(API.restore, { method:'POST', body: fd });
  const j = await res.json();
  if(j.error) return alert('Restore lỗi: ' + j.error);
  alert('Restore thành công');
  await loadLists();
  if(currentList) await loadStudents(currentList);
}

/* Helpers */
function escapeHtml(s){ return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }

/* Init */
loadLists();

</script>
</body>
</html>
    """)

# ---------------- API: LISTS ----------------
@app.route("/lists", methods=["GET"])
def api_lists():
    return jsonify(load_index())

@app.route("/lists/create", methods=["POST"])
def api_create():
    req = request.get_json() or {}
    name = req.get("name","").strip()
    if not name:
        return jsonify({"error":"Thiếu tên danh sách"}), 400
    idx = load_index()
    if name in idx:
        return jsonify({"error":"Tên đã tồn tại"}), 400
    idx.append(name)
    save_index(idx)
    save_list(name, [])
    return jsonify({"ok":True})

@app.route("/lists/delete", methods=["POST"])
def api_delete():
    req = request.get_json() or {}
    name = req.get("name","")
    if not name:
        return jsonify({"error":"Thiếu tên"}), 400
    idx = load_index()
    if name in idx:
        idx.remove(name)
        save_index(idx)
        try:
            os.remove(list_file(name))
        except:
            pass
        return jsonify({"ok":True})
    return jsonify({"error":"Không tìm thấy"}), 404

@app.route("/lists/rename", methods=["POST"])
def api_rename():
    req = request.get_json() or {}
    old = req.get("old"); new = req.get("new")
    if not old or not new:
        return jsonify({"error":"Thiếu tham số"}), 400
    idx = load_index()
    if old not in idx:
        return jsonify({"error":"Danh sách cũ không tồn tại"}), 404
    if new in idx:
        return jsonify({"error":"Tên mới đã tồn tại"}), 400
    oldf = list_file(old)
    newf = list_file(new)
    if os.path.exists(oldf):
        os.rename(oldf, newf)
    idx = [new if x==old else x for x in idx]
    save_index(idx)
    return jsonify({"ok":True})

# ---------------- API: STUDENTS CRUD ----------------
@app.route("/<listname>/list", methods=["GET"])
def api_list_students(listname):
    return jsonify(load_list(listname))

@app.route("/<listname>/add", methods=["POST"])
def api_add_student(listname):
    payload = request.get_json() or {}
    # cccd is primary if provided - else generate uuid id
    cccd = payload.get("cccd") or payload.get("id") or str(uuid.uuid4())
    h = payload.get("hocsinh","")
    l = payload.get("lop","")
    g = payload.get("gender","")
    m = payload.get("mon","")
    arr = load_list(listname)
    arr.append({"cccd": cccd, "id": cccd, "hocsinh": h, "lop": l, "gender": g, "mon": m})
    save_list(listname, arr)
    return jsonify({"ok":True})

@app.route("/<listname>/update", methods=["POST"])
def api_update_student(listname):
    payload = request.get_json() or {}
    old = payload.get("old") or {}
    new = payload.get("new") or {}
    arr = load_list(listname)
    for i, s in enumerate(arr):
        # support matching by cccd or previous id
        if s.get("cccd") == old.get("id") or s.get("id") == old.get("id"):
            arr[i]["cccd"] = new.get("cccd", arr[i].get("cccd", arr[i].get("id")))
            arr[i]["id"] = new.get("id", arr[i].get("id"))
            arr[i]["hocsinh"] = new.get("hocsinh", arr[i].get("hocsinh",""))
            arr[i]["lop"] = new.get("lop", arr[i].get("lop",""))
            arr[i]["gender"] = new.get("gender", arr[i].get("gender",""))
            arr[i]["mon"] = new.get("mon", arr[i].get("mon",""))
            break
    save_list(listname, arr)
    return jsonify({"ok":True})

@app.route("/<listname>/delete_student", methods=["POST"])
def api_delete_student(listname):
    payload = request.get_json() or {}
    sid = payload.get("id")
    arr = load_list(listname)
    # remove by cccd or id
    arr = [s for s in arr if (s.get("cccd") != sid and s.get("id") != sid)]
    save_list(listname, arr)
    return jsonify({"ok":True})

# ---------------- API: UPLOAD / DOWNLOAD ----------------
@app.route("/<listname>/upload", methods=["POST"])
def api_upload(listname):
    if 'file' not in request.files:
        return jsonify({"error":"No file"}), 400
    f = request.files['file']
    fname = f.filename.lower()
    try:
        if fname.endswith('.xlsx') or fname.endswith('.xls'):
            df = pd.read_excel(f, dtype=str, engine='openpyxl')
        else:
            # CSV: try utf-8 then cp1258 (windows)
            try:
                df = pd.read_csv(f, dtype=str, encoding='utf-8')
            except Exception:
                f.stream.seek(0)
                df = pd.read_csv(f, dtype=str, encoding='cp1258', errors='ignore')
    except Exception as e:
        return jsonify({"error": "Đọc file thất bại: " + str(e)}), 400

    def getcol(df, candidates):
        # return series if found
        for cand in candidates:
            if cand in df.columns:
                return df[cand]
        # try lowercase match
        cols = [c.lower().strip() for c in df.columns]
        for cand in candidates:
            lc = cand.lower()
            if lc in cols:
                return df.iloc[:, cols.index(lc)]
        return None

    # Accept many possible column names, prefer cccd/id if present, also gender column
    id_col = getcol(df, ['cccd','cccd','id','mã','ma','code'])
    name_hoten = getcol(df, ['hocsinh','họ và tên','hoten','ho ten','name'])
    lop_col = getcol(df, ['lop','class','lớp'])
    gender_col = getcol(df, ['gender','giới tính','gioitinh','sex'])
    mon_col = getcol(df, ['mon','monhoc','môn','môn học','subject','môn học yêu thích'])

    if name_hoten is None:
        name_hoten = pd.Series(['']*len(df))
    if lop_col is None:
        lop_col = pd.Series(['']*len(df))
    if mon_col is None:
        mon_col = pd.Series(['']*len(df))
    if gender_col is None:
        gender_col = pd.Series(['']*len(df))

    arr = load_list(listname)
    for i in range(len(df)):
        sid = None
        if id_col is not None:
            try:
                sid = str(id_col.iloc[i])
                if sid.strip()=='': sid = None
            except:
                sid = None
        if not sid:
            sid = str(uuid.uuid4())
        arr.append({
            "cccd": sid,
            "hocsinh": str(name_hoten.iloc[i]) if i < len(name_hoten) else "",
            "lop": str(lop_col.iloc[i]) if i < len(lop_col) else "",
            "gender": str(gender_col.iloc[i]) if i < len(gender_col) else "",
            "mon": str(mon_col.iloc[i]) if i < len(mon_col) else ""
        })
    save_list(listname, arr)
    return jsonify({"ok":True})

@app.route("/<listname>/download/xlsx", methods=["GET"])
def api_download_xlsx(listname):
    arr = load_list(listname)
    if not arr:
        return jsonify({"error":"No data"}), 404
    df = pd.DataFrame(arr)
    out = BytesIO()
    df.to_excel(out, index=False, engine='openpyxl')
    out.seek(0)
    return send_file(out, as_attachment=True, download_name=f"{listname}.xlsx", mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@app.route("/<listname>/download/csv", methods=["GET"])
def api_download_csv(listname):
    arr = load_list(listname)
    if not arr:
        return jsonify({"error":"No data"}), 404
    df = pd.DataFrame(arr)
    # Select and rename columns for the CSV export.
    columns_to_export = {
        "cccd": "CCCD",
        "hocsinh": "Học sinh",
        "lop": "Lớp",
        "gender": "Giới tính",
        "mon": "Môn học yêu thích"
    }
    df_export = df[columns_to_export.keys()].rename(columns=columns_to_export)
    out = BytesIO()
    df_export.to_csv(out, index=False, encoding='utf-8-sig')
    out.seek(0)
    return send_file(out, as_attachment=True, download_name=f"{listname}.csv", mimetype="text/csv")

# ---------------- API: STATS ----------------
@app.route("/<listname>/stats/subject", methods=["GET"])
def api_stats_subject(listname):
    arr = load_list(listname)
    counts = {}
    for s in arr:
        key = (s.get("mon") or "").strip() or "Chưa có"
        counts[key] = counts.get(key, 0) + 1
    return jsonify(counts)

@app.route("/<listname>/stats/class", methods=["GET"])
def api_stats_class(listname):
    arr = load_list(listname)
    counts = {}
    for s in arr:
        key = (s.get("lop") or "").strip() or "Chưa có"
        counts[key] = counts.get(key, 0) + 1
    return jsonify(counts)

@app.route("/<listname>/stats/class/<classname>", methods=["GET"])
def api_stats_class_detail(listname, classname):
    arr = load_list(listname)
    counts = {}
    for s in arr:
        if (s.get("lop") or "") == classname:
            key = (s.get("mon") or "").strip() or "Chưa có"
            counts[key] = counts.get(key, 0) + 1
    return jsonify(counts)

# ---------------- Backup / Restore ----------------
@app.route("/backup", methods=["GET"])
def api_backup():
    ensure_index()
    return send_file(INDEX_FILE, as_attachment=True, download_name="lists_index.json", mimetype="application/json")

@app.route("/restore", methods=["POST"])
def api_restore():
    if 'file' not in request.files:
        return jsonify({"error":"No file"}), 400
    f = request.files['file']
    try:
        content = f.read().decode('utf-8')
        loaded = json.loads(content)
        if not isinstance(loaded, list):
            return jsonify({"error":"Invalid format"}), 400
        save_index(loaded)
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"error":"Restore failed: "+str(e)}), 400


# --- THAY ĐỔI 3: Viết lại các hàm trợ giúp và endpoint AI cho Groq ---

# ----------------------------------------------------
# ⬇️ THÊM 2: Thêm hằng số SYSTEM_PROMPT_FILTER
# ----------------------------------------------------
SYSTEM_PROMPT_FILTER = """Bạn là một trợ lý AI phân tích dữ liệu học sinh thông minh, chuyên trả lời thống kê với định dạng ngắn gọn nhất. 
Nhiệm vụ của bạn là trả lời câu hỏi của người dùng dựa trên DỮ LIỆU ĐÃ ĐƯỢC LỌC SẴN.
Một tập lệnh Python đã phân tích câu hỏi của người dùng và lọc trước danh sách học sinh.

DỮ LIỆU TÓM TẮT (CỦA NHÓM ĐÃ LỌC):
---
{context}
---

Hãy tuân thủ các quy tắc sau:
1.  **Định dạng bắt buộc:** Trả lời bằng **một câu duy nhất**, chỉ chứa **số lượng học sinh khớp** và một câu dẫn phù hợp.
    * *Ví dụ:* "Có 5 học sinh tên Bảo thích môn Toán."
    * *Ví dụ:* "Tổng cộng có 150 học sinh trong danh sách."
2.  **Nghiêm cấm:** Không thêm bất kỳ chi tiết, phân tích, hoặc bình luận nào khác (ví dụ: không đề cập đến giới tính, lớp, hay môn học khác ngoài câu dẫn).
3.  **Trường hợp 0:** Nếu "Tổng số học sinh khớp: 0", hãy trả lời rõ ràng: "Không tìm thấy học sinh nào khớp với các tiêu chí đó."

Câu hỏi của người dùng: "{question}"
Câu trả lời của bạn:
"""
# ----------------------------------------------------


def groq_available():
    """Kiểm tra xem thư viện và API key của Groq đã sẵn sàng chưa."""
    if not groq:
        return False, "Gói 'groq' chưa được cài đặt."
    if not groq_client:
        return False, "Biến môi trường GROQ_API_KEY chưa được thiết lập."
    return True, None

def call_groq(prompt_text):
    """Hàm gọi API Groq và trả về kết quả."""
    ok, err = groq_available()
    if not ok:
        return {"error": err}
    try:
        chat_completion = groq_client.chat.completions.create(
            messages=[
                {
                    "role": "user",
                    "content": prompt_text,
                }
            ],
            model=GROQ_MODEL,
        )
        return {"result": chat_completion.choices[0].message.content}
    except Exception as e:
        # Ghi lại lỗi để debug
        traceback.print_exc()
        return {"error": f"Lỗi từ Groq API: {str(e)}"}

# ----------------------------------------------------
# ⬇️ CẬP NHẬT 3: Thay thế ai_chatbot bằng logic lọc full-text search
# ----------------------------------------------------
@app.route("/ai/chatbot", methods=["POST"])
def ai_chatbot():
    """
    Endpoint chatbot MỚI: Tích hợp logic lọc Python mạnh mẽ (full-text) trước khi gọi Groq.
    """
    data = request.get_json() or {}
    question = data.get("question", "").strip()
    listname = data.get("list", "") or data.get("listname", "")

    if not listname:
        return jsonify({"result": "Vui lòng chọn một danh sách trước khi đặt câu hỏi."})

    arr = load_list(listname)
    if not arr:
        return jsonify({"result": f"Danh sách '{listname}' không có dữ liệu."})

    # --- LOGIC LỌC TỪ KHÓA ---
    
    question_lower = question.lower()
    
    # 1. Tách các từ khóa tìm kiếm (Keywords)
    # Đã thêm các từ tổng quát vào stop_words
    stop_words = {
        "có", "bao", "nhiêu", "học", "sinh", "tên", "là", "và", 
        "của", "thích", "môn", "ở", "lớp", "thuộc", "hãy", "cho", "biết",
        "đếm", "số", "lượng", "em", "bạn", "tổng", "toàn", "cả", "hết",
        # Thêm các từ liên quan đến Top/Bottom để chúng không bị lọc nhầm
        "nhất", "được", "yêu", "thích", "không", "ít", "nhiều", "phổ", "biến"
    }
    
    # Tách các từ và chuẩn hóa
    keywords = [
        word.strip() for word in question_lower.split() 
        if word.strip() and word not in stop_words and len(word.strip()) > 1
    ]

    filtered_arr = []
    filters_applied = []

    if not keywords:
        # Nếu không có từ khóa quan trọng, dùng cả danh sách (Áp dụng cho câu hỏi tổng quát)
        filtered_arr = list(arr)
        filters_applied = ["toàn bộ danh sách"]
    else:
        filters_applied = keywords
        
        # 2. Lọc danh sách cho các câu hỏi cụ thể (ví dụ: Bảo + Toán)
        for s in arr:
            student_text_search = f"""
                {(s.get('hocsinh') or '').lower()}
                {(s.get('lop') or '').lower()}
                {(s.get('mon') or '').lower()}
                {(s.get('gender') or '').lower()}
            """
            
            all_keywords_match = True
            for kw in keywords:
                if kw not in student_text_search:
                    all_keywords_match = False
                    break
            
            if all_keywords_match:
                filtered_arr.append(s)

    # --- XÂY DỰNG CONTEXT MỚI DỰA TRÊN DỮ LIỆU ĐÃ LỌC ---
    stats = compute_basic_stats(filtered_arr) 
    
    context_lines = [f"Tổng số học sinh khớp: {stats['total']}"]
    is_general_query = len(keywords) == 0 # Nếu không còn từ khóa nào sau khi lọc stop_words

    # --- BỔ SUNG PHÂN TÍCH MÔN HỌC (CHO CÂU HỎI TỔNG QUÁT) ---
    if is_general_query and stats['subjects']:
        most_fav = stats['subjects'][0]
        
        # 1. Tìm môn học Ít yêu thích nhất (Loại bỏ "Chưa có")
        least_fav = None
        for subject, count in reversed(stats['subjects']):
            if subject != "Chưa có":
                least_fav = (subject, count)
                break
                
        context_lines.append(f"\nPhân tích Môn học TỔNG QUAN:")
        
        # 2. Xuất Môn Yêu thích nhất (Nếu không phải là "Chưa có")
        if most_fav[0] != "Chưa có":
            context_lines.append(f" - Yêu thích nhất: {most_fav[0]} ({most_fav[1]})")
        
        # 3. Xuất Môn Ít yêu thích nhất (Nếu tìm thấy và khác Môn yêu thích nhất)
        if least_fav and least_fav[0] != most_fav[0]:
            context_lines.append(f" - Ít yêu thích nhất: {least_fav[0]} ({least_fav[1]})")

        if most_fav[0] == "Chưa có" and stats['total'] > 0:
             context_lines.append(f" - Tất cả học sinh ({stats['total']} em) đều chưa điền dữ liệu môn học.")
        elif most_fav[0] != "Chưa có" and not least_fav:
             context_lines.append(f" - Chỉ có một môn học được điền: {most_fav[0]}.")


    if filters_applied and not is_general_query:
        # Chỉ hiển thị các từ khóa đã lọc cho các câu hỏi cụ thể
        context_lines.append(f"Các từ khóa lọc đã áp dụng: {', '.join(filters_applied)}")
    
    # Cung cấp thêm chi tiết nếu kết quả lọc có ý nghĩa (cho các câu hỏi cụ thể)
    if stats['total'] > 0 and stats['total'] <= 50 or (len(filters_applied) > 1 and not is_general_query):
        context_lines.append("\nChi tiết về nhóm đã lọc:")
        if stats.get('genders'):
             context_lines.append(" - Phân bố giới tính: " + ", ".join([f"{k} ({v})" for k,v in stats['genders']]))
        if stats['subjects']:
             # Hiển thị phân bố môn học trong nhóm nhỏ đã lọc
             context_lines.append(" - Các môn học chính: " + ", ".join([f"{k} ({v})" for k,v in stats['subjects'][:5]]))
        if stats['classes']:
             context_lines.append(" - Các lớp chính: " + ", ".join([f"{k} ({v})" for k,v in stats['classes'][:5]]))

    context = "\n".join(context_lines)

    # --- PROMPT MỚI ---
    # Sử dụng SYSTEM_PROMPT_FILTER đã định nghĩa
    prompt = SYSTEM_PROMPT_FILTER.format(context=context, question=question)
    
    resp = call_groq(prompt)
    if 'error' in resp:
        return jsonify({"error": resp['error']}), 500
    
    return jsonify({"result": resp.get("result", "")})

# ⬇️ CẬP NHẬT 4: Thay thế ai_comment để thêm 'gender' vào context
# ----------------------------------------------------
@app.route("/ai/comment", methods=["GET"])
def ai_comment():
    """
    Tạo nhận xét / tóm tắt AI cho một danh sách bằng Groq.
    Tham số query: ?list=<listname>
    """
    listname = request.args.get("list","")
    if not listname:
        return jsonify({"error":"Chưa chọn list"}), 400
    arr = load_list(listname)
    stats = compute_basic_stats(arr) # <-- Hàm này giờ đã có "genders"

    # Bổ sung 'genders' vào context (ctx)
    ctx_lines = [
        f"List: {listname}",
        f"Tổng số học sinh: {stats['total']}",
        f"Phân bố giới tính: " + ", ".join([f"{k}:{v}" for k,v in stats.get('genders', [])]),
        f"Top môn: " + ", ".join([f"{k}:{v}" for k,v in stats['subjects'][:6]]),
        f"Top lớp: " + ", ".join([f"{k}:{v}" for k,v in stats['classes'][:6]])
    ]
    ctx = "\n".join(ctx_lines)
    
    # Tạo prompt cho Groq
    prompt = f"""
    Bạn là trợ lý giúp viết phần 'Kết quả đạt được' và 'Nhận xét' cho dự án quản lý học sinh.
    Dữ liệu tóm tắt như sau:
    ---
    {ctx}
    ---
    Hãy viết 2 đoạn văn dựa trên dữ liệu trên:
    1.  **Tóm tắt kết quả đạt được:** Khoảng 3-5 câu, mô tả các số liệu chính (tổng số, giới tính, môn học).
    2.  **Nhận xét và Đề xuất:** Một nhận xét ngắn gọn (2-4 câu) về tình hình chung của học sinh và đề xuất 1-2 cải tiến có thể thực hiện.
    """
    
    resp = call_groq(prompt)
    if 'error' in resp:
        return jsonify({"error": resp['error']}), 500
    return jsonify({"result": resp.get("result","")})
# ----------------------------------------------------


@app.route("/ai/clean", methods=["POST"])
def ai_clean():
    """
    Làm sạch / chuẩn hóa tên hoặc các đoạn CSV bằng Groq.
    JSON đầu vào: { text: "..." }
    """
    data = request.get_json() or {}
    text = data.get("text","").strip()
    if not text:
        return jsonify({"error":"Thiếu text"}), 400
    
    # Tạo prompt cho Groq
    prompt = f"""
    Bạn là một trợ lý chuyên chuẩn hoá dữ liệu CSV. Hãy thực hiện các công việc sau trên đoạn dữ liệu CSV bên dưới:
    1.  Chuyển đổi tên riêng sang định dạng Title Case (VD: nguyễn văn a -> Nguyễn Văn A).
    2.  Loại bỏ các khoảng trắng thừa.
    3.  Chuẩn hoá cột 'Giới tính' thành một trong ba giá trị: 'Nam', 'Nữ', 'Khác'.
    4.  Giữ nguyên cấu trúc cột và header (nếu có).

    Chỉ trả về nội dung file CSV đã được chuẩn hoá, không thêm bất kỳ lời giải thích nào.

    Dữ liệu cần chuẩn hoá:
    ---
    {text}
    ---
    """
    
    resp = call_groq(prompt)
    if 'error' in resp:
        return jsonify({"error": resp['error']}), 500
    # Groq có thể trả về văn bản trong khối markdown, cần làm sạch
    cleaned_result = resp.get("result", "").strip()
    if cleaned_result.startswith("```csv"):
        cleaned_result = cleaned_result[6:]
    if cleaned_result.endswith("```"):
        cleaned_result = cleaned_result[:-3]
        
    return jsonify({"result": cleaned_result.strip()})


# ---------------- Run ----------------
def open_browser():
    webbrowser.open("http://127.0.0.1:5001")

if __name__ == "__main__":
    print("Starting server at http://127.0.0.1:5001")
    print("Using Groq AI. Ensure GROQ_API_KEY is set.")
    threading.Timer(1.0, open_browser).start()
    app.run(host="127.0.0.1", port=5001, debug=True)