import type {DemoState, Project} from '../../contracts';
export function validateProject(project:Project,state:DemoState):string{
 if(!project.name.trim()||!project.code.trim()||!project.client.trim())return 'Project name, code and client are required.';
 if(state.projects.some(p=>p.id!==project.id&&p.code.toLowerCase()===project.code.toLowerCase()))return 'This project code is already in use.';
 if(!Number.isFinite(project.allocatedSeconds)||project.allocatedSeconds<0||!Number.isFinite(project.budgetPaise)||project.budgetPaise<0)return 'Budgets and allocations must be zero or greater.';
 if(!project.managerIds.length)return 'Keep at least one manager assigned to this project.';
 if(project.managerIds.some(id=>!state.people.some(p=>p.id===id&&p.role==='manager')))return 'Choose a valid project manager.';
 if(project.memberIds.some(id=>!state.people.some(p=>p.id===id&&(p.role==='worker'||p.role==='manager')&&p.enabled)))return 'Choose valid team members.';
 if(Object.values(project.allocations).some(n=>!Number.isFinite(n)||n<0))return 'Team allocations must be zero or greater.';
 if(project.dueDate<project.startDate)return 'Due date cannot be before the start date.';
 if(new Set(project.folders.map(f=>f.toLowerCase())).size!==project.folders.length||project.folders.some(f=>!f.trim()))return 'Folder names must be nonempty and unique.';
 return '';
}
