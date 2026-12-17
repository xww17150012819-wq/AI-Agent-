import axios from 'axios'

export const api = axios.create({baseURL:'/api/v1',timeout:120000})
api.interceptors.request.use(config=>{const token=localStorage.getItem('kh_token');if(token)config.headers.Authorization=`Bearer ${token}`;return config})
api.interceptors.response.use(r=>r,err=>{if(err.response?.status===401){localStorage.removeItem('kh_token');window.dispatchEvent(new Event('auth-expired'))}return Promise.reject(err)})

export type User={id:string;username:string;display_name:string;department?:string;role:string;modules?:string[]}
export type DocumentItem={id:string;title:string;file_name:string;mime_type:string;size_bytes:number;content_hash:string;scope_type:string;org_id?:string;project_id?:string;category:string;access_level:string;process_chunking:boolean;process_graph:boolean;status:string;created_at:string}
export type SearchItem={chunk_id:string;doc_id:string;title:string;snippet:string;score:number;channels:string[]}

export async function login(username:string,password:string){return (await api.post('/auth/login',{username,password})).data}
export async function getMe(){return (await api.get<User>('/auth/me')).data}
export async function searchKnowledge(query:string,modes:string[],options:{scope?:string;categories?:string[];project_ids?:string[]}={}){return (await api.post('/knowledge/search',{query,modes,top_k:10,...options})).data}
export async function listDocuments(page=1,pageSize=100){return (await api.get('/documents',{params:{page,page_size:pageSize}})).data}
export async function listDocumentChunks(id:string){return (await api.get(`/documents/${id}/chunks?page_size=100`)).data}
export async function getDocumentGraph(id:string){return (await api.get(`/documents/${id}/graph`)).data}
export async function getDocumentOriginal(id:string){return (await api.get(`/documents/${id}/original`,{responseType:'blob'})).data as Blob}
export async function listOrganizations(){return (await api.get('/metadata/organizations')).data}
export async function createOrganization(name:string,code?:string){return (await api.post('/metadata/organizations',{name,code:code||undefined})).data}
export async function listProjects(){return (await api.get('/metadata/projects')).data}
export async function createProject(name:string,orgId:string,code?:string){return (await api.post('/metadata/projects',{name,org_id:orgId||undefined,code:code||undefined})).data}
export type UserPermission={access_level:'system'|'company'|'project'|'none';category_scope:'own'|'all';project_ids:string[];modules:string[]}
export async function getUserPermission(userId:string){return (await api.get<UserPermission>(`/admin/users/${userId}/permissions`)).data}
export async function saveUserPermission(userId:string,body:UserPermission){return (await api.put<UserPermission>(`/admin/users/${userId}/permissions`,body)).data}
export type RoleItem={id:string;key:string;name:string;desc:string;scope:'system'|'company'|'project'|'none';modules:string[]}
export async function listRoles(){return (await api.get<{items:RoleItem[]}>('/admin/roles')).data}
export async function createRole(body:Omit<RoleItem,'id'>){const {desc,...rest}=body;return (await api.post<RoleItem>('/admin/roles',{...rest,description:desc})).data}
export async function saveRole(id:string,body:Omit<RoleItem,'id'>){const {desc,...rest}=body;return (await api.put<RoleItem>(`/admin/roles/${id}`,{...rest,description:desc})).data}
export async function deleteRole(id:string){return (await api.delete(`/admin/roles/${id}`)).data}
export async function listDocumentImages(id:string){return (await api.get(`/documents/${id}/images`)).data}
export async function getDocumentImage(id:string,index:number){return (await api.get(`/documents/${id}/images/${index}`,{responseType:'blob'})).data as Blob}
export type MetadataRecommendation={scope_type:'company'|'project';org_id?:string|null;project_id?:string|null;category:string;access_level:string;confidence:number;reason:string}
export async function recommendDocumentMetadata(file:File){const form=new FormData();form.append('file',file);return (await api.post<MetadataRecommendation>('/documents/recommend-metadata',form)).data}
export async function uploadDocument(file:File,scopeType:string,orgId:string,category:string,accessLevel:string,modes:string[],projectId?:string){const form=new FormData();form.append('file',file);form.append('scope_type',scopeType);form.append('org_id',orgId);form.append('category',category);form.append('access_level',accessLevel);form.append('process_chunking',String(modes.includes('chunking')));form.append('process_graph',String(modes.includes('graph')));if(projectId)form.append('project_id',projectId);return (await api.post('/documents',form)).data}
