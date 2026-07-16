import {
  Activity,
  ArchiveRestore,
  BellRing,
  BookOpenCheck,
  ChevronRight,
  ClipboardCheck,
  DatabaseZap,
  FileSpreadsheet,
  FileSearch,
  FolderCheck,
  FolderKanban,
  LayoutDashboard,
  Menu,
  Newspaper,
  HeartPulse,
  Search,
  ShieldCheck,
  X,
  type LucideIcon,
} from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";

type NavigationItem = {
  to: string;
  label: string;
  icon: LucideIcon;
  end?: boolean;
  disabled?: boolean;
};

const navigation: Array<{ label: string; items: NavigationItem[] }> = [
  {
    label: "常用工作",
    items: [
      { to: "/compliance-watch/overview", label: "工作台", icon: LayoutDashboard, end: true },
      { to: "/compliance-watch/standards", label: "法规检索", icon: BookOpenCheck },
      { to: "/compliance-watch/checklists", label: "Checklist 原件", icon: FileSpreadsheet },
      { to: "/compliance-watch/checklist-templates", label: "Checklist 模板", icon: ClipboardCheck },
      { to: "/compliance-watch/knowledge", label: "经验检索", icon: Search },
      { to: "/compliance-watch/projects", label: "认证项目", icon: FolderCheck, end: true },
    ],
  },
  {
    label: "跟进与协作",
    items: [
      { to: "/compliance-watch/certification-intake", label: "待整理线索", icon: FolderKanban, end: true },
      { to: "/compliance-watch/changes", label: "法规变化", icon: BellRing },
      { to: "/compliance-watch/digests/weekly", label: "周度回顾", icon: Newspaper },
    ],
  },
  {
    label: "管理与设置",
    items: [
      { to: "/compliance-watch/sources", label: "法规来源管理", icon: DatabaseZap, end: true },
      { to: "/compliance-watch/sources/candidates", label: "待确认来源", icon: FileSearch },
      { to: "/compliance-watch/system/structured-sources", label: "数据连接", icon: FileSpreadsheet },
      { to: "/compliance-watch/system/operations", label: "系统状态", icon: HeartPulse },
      { to: "/compliance-watch/system/runs", label: "运行记录", icon: Activity },
      { to: "/compliance-watch/system/retention", label: "备份管理", icon: ArchiveRestore },
    ],
  },
];

function crumbs(pathname: string) {
  const labels: Record<string, string> = {
    "compliance-watch": "认证工作台",
    overview: "首页",
    "certification-intake": "待整理线索",
    projects: "认证项目",
    sources: "法规来源管理",
    candidates: "待确认来源",
    changes: "法规变化",
    digests: "周度回顾",
    weekly: "本周法规回顾",
    standards: "法规检索",
    compare: "版本对照",
    knowledge: "经验检索",
    checklists: "Checklist 原件",
    "checklist-templates": "Checklist 模板",
    published: "已发布版本",
    "structured-sources": "数据连接",
    operations: "系统状态",
    system: "管理与设置",
    runs: "运行记录",
    retention: "备份管理",
    review: "试点确认草稿",
    new: "新建",
    "notification-preview": "通知预览",
    "notification-outbox": "通知发送准备",
  };
  return pathname
    .split("/")
    .filter(Boolean)
    .map((segment) => labels[segment] ?? (segment.startsWith("cw") ? "详情" : segment));
}

export function AppShell({ children }: { children: ReactNode }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [search, setSearch] = useState("");
  const location = useLocation();
  const navigate = useNavigate();
  const breadcrumb = crumbs(location.pathname);
  const standardsContext = location.pathname.startsWith("/compliance-watch/standards");
  const registryContext = location.pathname.startsWith("/compliance-watch/system/structured-sources");
  const intakeContext = location.pathname.startsWith("/compliance-watch/certification-intake");

  function submitSearch(event: FormEvent) {
    event.preventDefault();
    const query = search.trim();
    const destination = registryContext
      ? "/compliance-watch/system/structured-sources"
      : intakeContext
      ? "/compliance-watch/certification-intake"
      : standardsContext
      ? "/compliance-watch/standards"
      : "/compliance-watch/knowledge";
    navigate(`${destination}${query ? `?q=${encodeURIComponent(query)}` : ""}`);
    setMenuOpen(false);
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar ${menuOpen ? "sidebar--open" : ""}`}>
        <div className="brand">
          <span className="brand__mark"><ShieldCheck size={20} /></span>
          <span><strong>认证工作台</strong><small>法规检索 · Checklist 与经验 · 项目协作</small></span>
          <button className="icon-button sidebar__close" onClick={() => setMenuOpen(false)} aria-label="关闭导航"><X /></button>
        </div>
        <nav aria-label="主导航">
          {navigation.map((section) => (
            <div className="nav-section" key={section.label}>
              <span className="nav-section__label">{section.label}</span>
              {section.items.map(({ to, label, icon: Icon, disabled, end }) =>
                disabled ? (
                  <span className="nav-item nav-item--disabled" key={to} aria-disabled="true">
                    <Icon size={18} /><span>{label}</span><small>后续</small>
                  </span>
                ) : (
                  <NavLink key={to} to={to} end={end} className={({ isActive }) => `nav-item ${isActive ? "nav-item--active" : ""}`} onClick={() => setMenuOpen(false)}>
                    <Icon size={18} /><span>{label}</span>
                  </NavLink>
                ),
              )}
            </div>
          ))}
        </nav>
        <div className="sidebar__gate">
          <span className="pulse-dot" />
          <div><strong>安全模式</strong><span>查看不改原文 · 未授权不发送</span></div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <button className="icon-button topbar__menu" onClick={() => setMenuOpen(true)} aria-label="打开导航"><Menu /></button>
          <div className="breadcrumbs" aria-label="面包屑">
            {breadcrumb.map((item, index) => (
              <span key={`${item}-${index}`}>{index ? <ChevronRight size={14} /> : null}{item}</span>
            ))}
          </div>
          <form className="global-search" onSubmit={submitSearch} role="search">
            <Search size={17} />
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder={registryContext ? "搜索数据来源" : intakeContext ? "搜索项目线索或关键词" : standardsContext ? "搜索国家、市场、标准号或认证" : "搜索 Checklist、案例或测试经验"}
              aria-label="全局搜索"
              maxLength={120}
            />
            <kbd>↵</kbd>
          </form>
          <div className="topbar__mode"><span />当前资料</div>
        </header>
        <main>{children}</main>
      </div>
      {menuOpen ? <button className="sidebar-backdrop" aria-label="关闭导航" onClick={() => setMenuOpen(false)} /> : null}
    </div>
  );
}
