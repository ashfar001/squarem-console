import { createElement, type ReactElement } from 'react'
import DashboardPage from './pages/Dashboard'
import LivePage from './pages/Live'
import HoursPage from './pages/Hours'
import AlertsPage from './pages/Alerts'
import ProjectsPage from './pages/Projects'
import ProjectDetail from './pages/ProjectDetail'
import WorkersPage from './pages/Workers'
import DevicesPage from './pages/Devices'
import SessionsPage from './pages/Sessions'
import ReportsPage from './pages/Reports'
import FilesPage from './pages/Files'

export interface AppRoute {
  path: string // relative to the shell (the index redirects to 'live')
  label: string
  adminOnly: boolean
  element: ReactElement
  nav?: boolean // false: routed but not shown in the sidebar (default true)
}

// 02/05 extends this table (replace the Files placeholder, add pages).
export const routes: AppRoute[] = [
  { path: 'live', label: 'Live board', adminOnly: false, element: createElement(LivePage) },
  { path: 'dashboard', label: 'Dashboard', adminOnly: false, element: createElement(DashboardPage) },
  { path: 'hours', label: 'Hours', adminOnly: false, element: createElement(HoursPage) },
  { path: 'alerts', label: 'Alerts', adminOnly: false, element: createElement(AlertsPage) },
  { path: 'projects', label: 'Projects', adminOnly: false, element: createElement(ProjectsPage) },
  { path: 'projects/:id', label: 'Project', adminOnly: false, nav: false, element: createElement(ProjectDetail) },
  { path: 'sessions', label: 'Sessions', adminOnly: false, element: createElement(SessionsPage) },
  { path: 'reports', label: 'Daily reports', adminOnly: false, element: createElement(ReportsPage) },
  { path: 'files', label: 'Files', adminOnly: false, element: createElement(FilesPage) },
  { path: 'workers', label: 'Workers', adminOnly: true, element: createElement(WorkersPage) },
  { path: 'devices', label: 'Devices', adminOnly: true, element: createElement(DevicesPage) },
]
