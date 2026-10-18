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
import FinanceOverview from './pages/finance/Overview'
import FinanceExpenses from './pages/finance/Expenses'
import FinanceInvoices from './pages/finance/Invoices'
import CostRates from './pages/finance/CostRates'
import type { IconName } from './ui/icons'

export interface AppRoute {
  path: string // relative to the shell (the index redirects to 'live')
  label: string
  adminOnly: boolean
  element: ReactElement
  nav?: boolean // false: routed but not shown in the sidebar (default true)
  icon?: IconName // sidebar icon
  group?: 'Monitor' | 'Work' | 'Finance' | 'Admin' // sidebar group; routes without a group are not listed (e.g. dashboard)
}

// 02/05 extends this table (replace the Files placeholder, add pages).
export const routes: AppRoute[] = [
  { path: 'live', label: 'Live board', adminOnly: false, icon: 'live', group: 'Monitor', element: createElement(LivePage) },
  { path: 'dashboard', label: 'Dashboard', adminOnly: false, element: createElement(DashboardPage) },
  { path: 'hours', label: 'Hours', adminOnly: false, icon: 'clock', group: 'Monitor', element: createElement(HoursPage) },
  { path: 'alerts', label: 'Alerts', adminOnly: false, icon: 'bell', group: 'Monitor', element: createElement(AlertsPage) },
  { path: 'projects', label: 'Projects', adminOnly: false, icon: 'folder', group: 'Work', element: createElement(ProjectsPage) },
  { path: 'projects/:id', label: 'Project', adminOnly: false, nav: false, element: createElement(ProjectDetail) },
  { path: 'files', label: 'Files', adminOnly: false, icon: 'file', group: 'Work', element: createElement(FilesPage) },
  { path: 'reports', label: 'Daily reports', adminOnly: false, icon: 'report', group: 'Work', element: createElement(ReportsPage) },
  { path: 'sessions', label: 'Sessions', adminOnly: false, icon: 'sessions', group: 'Work', element: createElement(SessionsPage) },
  { path: 'finance', label: 'Overview', adminOnly: false, icon: 'report', group: 'Finance', element: createElement(FinanceOverview) },
  { path: 'expenses', label: 'Expenses', adminOnly: false, icon: 'file', group: 'Finance', element: createElement(FinanceExpenses) },
  { path: 'invoices', label: 'Invoices', adminOnly: false, icon: 'sessions', group: 'Finance', element: createElement(FinanceInvoices) },
  { path: 'workers', label: 'Workers', adminOnly: true, icon: 'users', group: 'Admin', element: createElement(WorkersPage) },
  { path: 'devices', label: 'Devices', adminOnly: true, icon: 'device', group: 'Admin', element: createElement(DevicesPage) },
  { path: 'cost-rates', label: 'Cost rates', adminOnly: true, icon: 'clock', group: 'Admin', element: createElement(CostRates) },
]
