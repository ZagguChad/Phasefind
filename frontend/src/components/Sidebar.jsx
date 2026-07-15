import React, { useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';

const navItems = [
  { path: '/',           icon: '🏠', label: 'Dashboard' },
  { path: '/memory',     icon: '🧠', label: 'Memory' },
  { path: '/documents',  icon: '📄', label: 'Documents' },
  { path: '/browser',    icon: '🌐', label: 'Browser' },
  { path: '/history',    icon: '📋', label: 'History' },
  { path: '/knowledge',  icon: '📚', label: 'Knowledge' },
  { path: '/settings',   icon: '⚙️', label: 'Settings' },
  { path: '/logs',       icon: '📊', label: 'Logs' },
];

export default function Sidebar() {
  const [collapsed, setCollapsed] = useState(false);
  const location = useLocation();

  return (
    <aside className={`sidebar glass-sidebar ${collapsed ? 'collapsed' : ''}`}>
      <div className="sidebar-logo">
        <div className="sidebar-logo-icon">⚡</div>
        {!collapsed && (
          <div>
            <div className="sidebar-logo-text">POMpil</div>
            <div className="sidebar-logo-sub">AI Agent</div>
          </div>
        )}
      </div>

      <nav className="sidebar-nav">
        {navItems.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            className={({ isActive }) =>
              `sidebar-item ${isActive ? 'active' : ''}`
            }
            end={item.path === '/'}
          >
            <span className="sidebar-item-icon">{item.icon}</span>
            {!collapsed && <span className="sidebar-item-text">{item.label}</span>}
          </NavLink>
        ))}
      </nav>

      <button
        className="sidebar-collapse-btn"
        onClick={() => setCollapsed(!collapsed)}
        title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
      >
        {collapsed ? '▶' : '◀'}
      </button>
    </aside>
  );
}
