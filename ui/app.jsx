const { useState, useEffect, useRef, useCallback } = React;

const CONFIG = { WS_URL: 'ws://127.0.0.1:8765/ws/', API_URL: 'http://127.0.0.1:8765/api/v1', RECONNECT_DELAY: 3000 };

const Icons = {
    logo: '🤖', task: '📋', history: '📜', settings: '⚙️', connectors: '🔌',
    folder: '📁', folderOpen: '📂', file: '📄', plus: '➕', play: '▶️',
    pause: '⏸️', stop: '⏹️', check: '✓', cross: '✕', warning: '⚠️',
    info: 'ℹ️', tool: '🔧', thinking: '💭', success: '✅', error: '❌',
    loading: '⏳', search: '🔍', browser: '🌐', terminal: '💻',
    document: '📝', email: '📧', clock: '🕐', agent: '🤖'
};

function generateId() { return 'id_' + Math.random().toString(36).substr(2, 9); }
function formatTime(date) { return new Date(date).toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' }); }

function useWebSocket(sessionId) {
    const [isConnected, setIsConnected] = useState(false);
    const [lastMessage, setLastMessage] = useState(null);
    const wsRef = useRef(null);
    const reconnectTimeoutRef = useRef(null);

    const connect = useCallback(() => {
        if (wsRef.current?.readyState === WebSocket.OPEN) return;
        const ws = new WebSocket(CONFIG.WS_URL + sessionId);
        ws.onopen = () => { console.log('WebSocket connected'); setIsConnected(true); };
        ws.onclose = () => { console.log('WebSocket disconnected'); setIsConnected(false); reconnectTimeoutRef.current = setTimeout(connect, CONFIG.RECONNECT_DELAY); };
        ws.onerror = (error) => { console.error('WebSocket error:', error); };
        ws.onmessage = (event) => { try { setLastMessage(JSON.parse(event.data)); } catch (e) { console.error('Parse error:', e); } };
        wsRef.current = ws;
    }, [sessionId]);

    const send = useCallback((data) => { if (wsRef.current?.readyState === WebSocket.OPEN) wsRef.current.send(JSON.stringify(data)); }, []);
    useEffect(() => { connect(); return () => { clearTimeout(reconnectTimeoutRef.current); wsRef.current?.close(); }; }, [connect]);
    return { isConnected, lastMessage, send };
}

function App() {
    const [sessionId] = useState(() => generateId());
    const [activeView, setActiveView] = useState('tasks');
    const [currentTask, setCurrentTask] = useState(null);
    const [taskHistory, setTaskHistory] = useState([]);
    const [folders, setFolders] = useState([]);
    const [showApproval, setShowApproval] = useState(null);
    const { isConnected, lastMessage, send } = useWebSocket(sessionId);

    useEffect(() => {
        if (!lastMessage) return;
        console.log('Received:', lastMessage);
        switch (lastMessage.type) {
            case 'plan_created':
                setCurrentTask(prev => ({ ...prev, status: 'planning', plan: lastMessage.plan }));
                break;
            case 'plan_approved':
                setCurrentTask(prev => ({ ...prev, status: 'running' }));
                break;
            case 'step_started':
                setCurrentTask(prev => ({ ...prev, currentStep: lastMessage.step_index, progress: [...(prev?.progress || []), { type: 'step_start', step: lastMessage.step, timestamp: Date.now() }] }));
                break;
            case 'step_completed':
                setCurrentTask(prev => ({ ...prev, progress: [...(prev?.progress || []), { type: 'step_complete', step: lastMessage.step, result: lastMessage.result, timestamp: Date.now() }] }));
                break;
            case 'tool_call':
                setCurrentTask(prev => ({ ...prev, progress: [...(prev?.progress || []), { type: 'tool_call', tool: lastMessage.tool, action: lastMessage.action, params: lastMessage.params, timestamp: Date.now() }] }));
                break;
            case 'tool_result':
                setCurrentTask(prev => ({ ...prev, progress: [...(prev?.progress || []), { type: 'tool_result', tool: lastMessage.tool, success: lastMessage.success, output: lastMessage.output, error: lastMessage.error, timestamp: Date.now() }] }));
                break;
            case 'thinking':
                setCurrentTask(prev => ({ ...prev, progress: [...(prev?.progress || []), { type: 'thinking', content: lastMessage.content, timestamp: Date.now() }] }));
                break;
            case 'approval_required':
                setShowApproval({ id: lastMessage.approval_id, action: lastMessage.action, details: lastMessage.details, category: lastMessage.category });
                break;
            case 'task_completed':
                setCurrentTask(prev => { const completed = { ...prev, status: 'completed', result: lastMessage.result, completedAt: Date.now() }; setTaskHistory(h => [completed, ...h]); return completed; });
                break;
            case 'task_failed':
                setCurrentTask(prev => ({ ...prev, status: 'failed', error: lastMessage.error }));
                break;
            case 'response': case 'chunk':
                setCurrentTask(prev => ({ ...prev, progress: [...(prev?.progress || []), { type: 'response', content: lastMessage.content || lastMessage.text, timestamp: Date.now() }] }));
                break;
        }
    }, [lastMessage]);

    const startTask = (description, selectedFolders) => {
        const task = { id: generateId(), description, folders: selectedFolders, status: 'planning', plan: null, progress: [], currentStep: 0, startedAt: Date.now() };
        setCurrentTask(task);
        send({ type: 'task', task_id: task.id, description, folders: selectedFolders, session_id: sessionId });
    };

    const approvePlan = () => { send({ type: 'approve_plan', task_id: currentTask?.id }); setCurrentTask(prev => ({ ...prev, status: 'running' })); };
    const handleApproval = (approved) => { send({ type: 'approval_response', approval_id: showApproval.id, approved }); setShowApproval(null); };
    const pauseTask = () => { send({ type: 'pause_task', task_id: currentTask?.id }); setCurrentTask(prev => ({ ...prev, status: 'paused' })); };
    const resumeTask = () => { send({ type: 'resume_task', task_id: currentTask?.id }); setCurrentTask(prev => ({ ...prev, status: 'running' })); };
    const cancelTask = () => { send({ type: 'cancel_task', task_id: currentTask?.id }); setCurrentTask(prev => ({ ...prev, status: 'cancelled' })); };
    const addFolder = (path) => { if (path && !folders.includes(path)) setFolders([...folders, path]); };
    const removeFolder = (path) => { setFolders(folders.filter(f => f !== path)); };

    return (
        React.createElement('div', { className: 'app' },
            React.createElement(Sidebar, { activeView, setActiveView, isConnected, currentTask, onNewTask: () => setCurrentTask(null) }),
            React.createElement('main', { className: 'main-content' },
                React.createElement(MainHeader, { activeView, currentTask }),
                activeView === 'tasks' && (currentTask ?
                    React.createElement(ExecutionView, { task: currentTask, folders, onApprovePlan: approvePlan, onPause: pauseTask, onResume: resumeTask, onCancel: cancelTask, onAddFolder: addFolder, onRemoveFolder: removeFolder }) :
                    React.createElement(TaskInputView, { folders, onStartTask: startTask, onAddFolder: addFolder, onRemoveFolder: removeFolder, isConnected })),
                activeView === 'history' && React.createElement(HistoryView, { tasks: taskHistory, onSelectTask: setCurrentTask }),
                activeView === 'connectors' && React.createElement(ConnectorsView, null),
                activeView === 'settings' && React.createElement(SettingsView, null)
            ),
            showApproval && React.createElement(ApprovalModal, { approval: showApproval, onApprove: () => handleApproval(true), onReject: () => handleApproval(false), onClose: () => setShowApproval(null) })
        )
    );
}

function Sidebar({ activeView, setActiveView, isConnected, currentTask, onNewTask }) {
    return React.createElement('aside', { className: 'sidebar' },
        React.createElement('div', { className: 'sidebar-header' },
            React.createElement('div', { className: 'logo' },
                React.createElement('div', { className: 'logo-icon' }, Icons.logo),
                React.createElement('div', { className: 'logo-text' },
                    React.createElement('span', { className: 'logo-title' }, 'Local Cowork'),
                    React.createElement('span', { className: 'logo-subtitle' }, 'Desktop AI Agent')
                )
            )
        ),
        React.createElement('button', { className: 'new-task-btn', onClick: onNewTask }, Icons.plus, ' New Task'),
        React.createElement('nav', { className: 'sidebar-nav' },
            React.createElement('div', { className: 'nav-section' },
                React.createElement('div', { className: 'nav-section-title' }, 'Workspace'),
                React.createElement('div', { className: `nav-item ${activeView === 'tasks' ? 'active' : ''}`, onClick: () => setActiveView('tasks') },
                    React.createElement('span', { className: 'nav-item-icon' }, Icons.task),
                    React.createElement('span', { className: 'nav-item-label' }, 'Tasks'),
                    currentTask?.status === 'running' && React.createElement('span', { className: 'nav-item-badge' }, '1')
                ),
                React.createElement('div', { className: `nav-item ${activeView === 'history' ? 'active' : ''}`, onClick: () => setActiveView('history') },
                    React.createElement('span', { className: 'nav-item-icon' }, Icons.history),
                    React.createElement('span', { className: 'nav-item-label' }, 'History')
                )
            ),
            React.createElement('div', { className: 'nav-section' },
                React.createElement('div', { className: 'nav-section-title' }, 'Configuration'),
                React.createElement('div', { className: `nav-item ${activeView === 'connectors' ? 'active' : ''}`, onClick: () => setActiveView('connectors') },
                    React.createElement('span', { className: 'nav-item-icon' }, Icons.connectors),
                    React.createElement('span', { className: 'nav-item-label' }, 'Connectors')
                ),
                React.createElement('div', { className: `nav-item ${activeView === 'settings' ? 'active' : ''}`, onClick: () => setActiveView('settings') },
                    React.createElement('span', { className: 'nav-item-icon' }, Icons.settings),
                    React.createElement('span', { className: 'nav-item-label' }, 'Settings')
                )
            )
        ),
        React.createElement('div', { className: 'sidebar-footer' },
            React.createElement('div', { className: 'connection-status' },
                React.createElement('div', { className: `status-indicator ${isConnected ? 'connected' : ''}` }),
                React.createElement('span', null, isConnected ? 'Connected' : 'Disconnected')
            )
        )
    );
}

function MainHeader({ activeView, currentTask }) {
    const titles = { tasks: currentTask ? 'Task Execution' : 'New Task', history: 'Task History', connectors: 'Connectors', settings: 'Settings' };
    return React.createElement('header', { className: 'main-header' },
        React.createElement('div', { className: 'header-title' }, React.createElement('h1', null, titles[activeView])),
        React.createElement('div', { className: 'header-actions' }, React.createElement('button', { className: 'header-btn' }, Icons.info, ' Help'))
    );
}

function TaskInputView({ folders, onStartTask, onAddFolder, onRemoveFolder, isConnected }) {
    const [taskDescription, setTaskDescription] = useState('');
    const handleSubmit = () => { if (taskDescription.trim() && isConnected) { onStartTask(taskDescription.trim(), folders); setTaskDescription(''); } };
    const handleKeyDown = (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); handleSubmit(); } };
    const quickTasks = [
        { label: '📁 Organize Downloads', task: 'Organize my Downloads folder by file type, rename generic files based on content, and flag duplicates.' },
        { label: '📊 Analyze CSV', task: 'Read the CSV file in the selected folder, analyze the data, and create a summary report.' },
        { label: '📝 Draft Document', task: 'Create a professional Word document with the outline I describe.' },
        { label: '🔍 Research Topic', task: 'Research and compile information about a topic into a structured document.' }
    ];

    return React.createElement('div', { className: 'task-view' },
        React.createElement('div', { className: 'empty-state' },
            React.createElement('div', { className: 'empty-state-icon' }, Icons.task),
            React.createElement('h2', null, 'What would you like to accomplish?'),
            React.createElement('p', null, 'Describe your task and Local Cowork will plan the steps, show you the approach, and execute it on your behalf.')
        ),
        React.createElement('div', { className: 'task-input-area' },
            React.createElement('div', { className: 'task-input-container' },
                React.createElement('div', { style: { marginBottom: '16px' } },
                    React.createElement('div', { style: { fontSize: '13px', fontWeight: '500', marginBottom: '8px', color: 'var(--text-secondary)' } }, 'Working Folders'),
                    React.createElement('div', { className: 'folder-list', style: { display: 'flex', flexWrap: 'wrap', gap: '8px' } },
                        folders.map(folder => React.createElement('div', { key: folder, className: 'folder-item', style: { display: 'inline-flex', padding: '6px 10px' } },
                            React.createElement('span', { className: 'folder-item-icon' }, Icons.folder),
                            React.createElement('span', { className: 'folder-item-path', style: { maxWidth: '150px' } }, folder),
                            React.createElement('button', { className: 'folder-item-remove', onClick: () => onRemoveFolder(folder) }, Icons.cross)
                        )),
                        React.createElement('button', { className: 'option-btn', onClick: () => { const path = prompt('Enter folder path (e.g., ~/Downloads):'); if (path) onAddFolder(path); } }, Icons.plus, ' Add Folder')
                    )
                ),
                React.createElement('div', { className: 'task-input-wrapper' },
                    React.createElement('textarea', { className: 'task-input', placeholder: "Describe the outcome you want. For example: 'Organize my Downloads folder by file type and create a summary of what's there.'", value: taskDescription, onChange: (e) => setTaskDescription(e.target.value), onKeyDown: handleKeyDown, rows: 3 }),
                    React.createElement('div', { className: 'task-input-footer' },
                        React.createElement('div', { className: 'task-input-options' }, React.createElement('span', { style: { fontSize: '12px', color: 'var(--text-tertiary)' } }, isConnected ? '⌘+Enter to start' : 'Connecting...')),
                        React.createElement('button', { className: 'submit-btn', onClick: handleSubmit, disabled: !taskDescription.trim() || !isConnected }, Icons.play, ' Start Task')
                    )
                ),
                React.createElement('div', { style: { marginTop: '16px' } },
                    React.createElement('div', { style: { fontSize: '12px', color: 'var(--text-tertiary)', marginBottom: '8px' } }, 'Quick Tasks'),
                    React.createElement('div', { style: { display: 'flex', flexWrap: 'wrap', gap: '8px' } },
                        quickTasks.map((qt, i) => React.createElement('button', { key: i, className: 'option-btn', onClick: () => setTaskDescription(qt.task) }, qt.label))
                    )
                )
            )
        )
    );
}

function ExecutionView({ task, folders, onApprovePlan, onPause, onResume, onCancel, onAddFolder, onRemoveFolder }) {
    const progressEndRef = useRef(null);
    useEffect(() => { progressEndRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [task?.progress?.length]);
    const statusLabels = { planning: 'Planning', waiting_approval: 'Waiting for Approval', running: 'Running', paused: 'Paused', completed: 'Completed', failed: 'Failed', cancelled: 'Cancelled' };

    return React.createElement('div', { className: 'execution-view' },
        React.createElement('div', { className: 'execution-main' },
            React.createElement('div', { className: 'task-summary-bar' },
                React.createElement('div', { className: `task-status-badge ${task.status}` },
                    task.status === 'running' && React.createElement('span', { className: 'loading-spinner', style: { width: '12px', height: '12px', marginRight: '6px' } }),
                    statusLabels[task.status] || task.status
                ),
                React.createElement('div', { className: 'task-description' }, task.description),
                React.createElement('div', { className: 'task-controls' },
                    task.status === 'running' && React.createElement('button', { className: 'control-btn', onClick: onPause }, Icons.pause, ' Pause'),
                    task.status === 'paused' && React.createElement('button', { className: 'control-btn', onClick: onResume }, Icons.play, ' Resume'),
                    ['running', 'paused', 'planning'].includes(task.status) && React.createElement('button', { className: 'control-btn danger', onClick: onCancel }, Icons.stop, ' Cancel')
                )
            ),
            task.plan && React.createElement('div', { className: 'plan-preview' },
                React.createElement('div', { className: 'plan-header' },
                    React.createElement('h3', null, Icons.task, ' Execution Plan'),
                    task.status === 'planning' && React.createElement('div', { className: 'plan-actions' }, React.createElement('button', { className: 'control-btn', onClick: onApprovePlan }, Icons.check, ' Approve & Start'))
                ),
                React.createElement('div', { className: 'plan-steps' },
                    task.plan.steps?.map((step, index) => React.createElement('div', { key: index, className: `plan-step ${index === task.currentStep ? 'current' : index < task.currentStep ? 'completed' : ''}` },
                        React.createElement('div', { className: 'step-number' }, index + 1),
                        React.createElement('div', { className: 'step-content' },
                            React.createElement('div', { className: 'step-title' }, step.title || step.description),
                            step.tool && React.createElement('div', { className: 'step-description' }, 'Tool: ', step.tool, '.', step.action)
                        ),
                        React.createElement('div', { className: 'step-status' }, index < task.currentStep ? Icons.success : index === task.currentStep && task.status === 'running' ? Icons.loading : '')
                    ))
                )
            ),
            React.createElement('div', { className: 'progress-stream' },
                task.progress?.map((item, index) => React.createElement(ProgressItem, { key: index, item })),
                React.createElement('div', { ref: progressEndRef })
            )
        ),
        React.createElement('aside', { className: 'execution-sidebar' },
            React.createElement('div', { className: 'sidebar-section' },
                React.createElement('div', { className: 'sidebar-section-title' }, 'Folder Access'),
                React.createElement('div', { className: 'folder-list' },
                    folders.map(folder => React.createElement('div', { key: folder, className: 'folder-item' },
                        React.createElement('span', { className: 'folder-item-icon' }, Icons.folder),
                        React.createElement('span', { className: 'folder-item-path' }, folder),
                        React.createElement('button', { className: 'folder-item-remove', onClick: () => onRemoveFolder(folder) }, Icons.cross)
                    ))
                ),
                React.createElement('button', { className: 'add-folder-btn', onClick: () => { const path = prompt('Enter folder path:'); if (path) onAddFolder(path); } }, Icons.plus, ' Grant Access')
            ),
            React.createElement('div', { className: 'sidebar-section' },
                React.createElement('div', { className: 'sidebar-section-title' }, 'Agent Activity'),
                React.createElement('div', { className: 'agent-list' },
                    React.createElement('div', { className: 'agent-item' },
                        React.createElement('div', { className: `agent-indicator ${task.status === 'running' ? 'active' : ''}` }),
                        React.createElement('div', { className: 'agent-info' },
                            React.createElement('div', { className: 'agent-name' }, 'Main Agent'),
                            React.createElement('div', { className: 'agent-status' }, task.status === 'running' ? 'Executing...' : 'Idle')
                        )
                    )
                )
            ),
            React.createElement('div', { className: 'sidebar-section' },
                React.createElement('div', { className: 'sidebar-section-title' }, 'Task Info'),
                React.createElement('div', { style: { fontSize: '12px', color: 'var(--text-secondary)' } },
                    React.createElement('div', { style: { marginBottom: '8px' } }, React.createElement('strong', null, 'Started:'), ' ', formatTime(task.startedAt)),
                    task.completedAt && React.createElement('div', { style: { marginBottom: '8px' } }, React.createElement('strong', null, 'Completed:'), ' ', formatTime(task.completedAt)),
                    React.createElement('div', null, React.createElement('strong', null, 'Steps:'), ' ', task.currentStep || 0, ' / ', task.plan?.steps?.length || '?')
                )
            )
        )
    );
}

function ProgressItem({ item }) {
    const getIcon = () => {
        switch (item.type) {
            case 'tool_call': return { icon: Icons.tool, className: 'tool' };
            case 'tool_result': return { icon: item.success ? Icons.success : Icons.error, className: item.success ? 'success' : 'error' };
            case 'thinking': return { icon: Icons.thinking, className: 'thinking' };
            case 'step_start': return { icon: Icons.play, className: 'tool' };
            case 'step_complete': return { icon: Icons.check, className: 'success' };
            case 'response': return { icon: Icons.agent, className: 'thinking' };
            default: return { icon: Icons.info, className: 'tool' };
        }
    };
    const { icon, className } = getIcon();
    const getTitle = () => {
        switch (item.type) {
            case 'tool_call': return `Calling ${item.tool}.${item.action}`;
            case 'tool_result': return item.success ? 'Tool completed' : 'Tool failed';
            case 'thinking': return 'Thinking...';
            case 'step_start': return `Starting: ${item.step?.title || item.step?.description}`;
            case 'step_complete': return `Completed: ${item.step?.title || item.step?.description}`;
            case 'response': return 'Response';
            default: return item.type;
        }
    };

    return React.createElement('div', { className: 'progress-item' },
        React.createElement('div', { className: `progress-icon ${className}` }, icon),
        React.createElement('div', { className: 'progress-content' },
            React.createElement('div', { className: 'progress-title' }, getTitle()),
            item.params && React.createElement('div', { className: 'progress-detail' }, 'Parameters: ', JSON.stringify(item.params, null, 2).slice(0, 100), '...'),
            (item.output || item.content || item.error) && React.createElement('div', { className: 'progress-output' }, item.output || item.content || item.error),
            item.result && React.createElement('div', { className: 'progress-output' }, item.result),
            React.createElement('div', { className: 'progress-time' }, formatTime(item.timestamp))
        )
    );
}

function ApprovalModal({ approval, onApprove, onReject, onClose }) {
    return React.createElement('div', { className: 'modal-overlay', onClick: onClose },
        React.createElement('div', { className: 'modal', onClick: e => e.stopPropagation() },
            React.createElement('div', { className: 'modal-header' },
                React.createElement('div', { className: 'modal-header-icon' }, Icons.warning),
                React.createElement('div', { className: 'modal-header-text' },
                    React.createElement('h2', null, 'Approval Required'),
                    React.createElement('p', null, 'This action requires your permission to proceed')
                )
            ),
            React.createElement('div', { className: 'modal-body' },
                React.createElement('div', { className: 'approval-action' },
                    React.createElement('div', { className: 'approval-action-label' }, 'Action'),
                    React.createElement('div', { className: 'approval-action-value' }, approval.action)
                ),
                approval.details && React.createElement('div', { className: 'approval-details' }, React.createElement('strong', null, 'Details:'), React.createElement('br', null), typeof approval.details === 'object' ? JSON.stringify(approval.details, null, 2) : approval.details),
                approval.category === 'critical' && React.createElement('div', { className: 'approval-warning' },
                    React.createElement('span', { className: 'approval-warning-icon' }, Icons.warning),
                    React.createElement('span', { className: 'approval-warning-text' }, 'This is a critical action that may have significant effects. Please review carefully.')
                )
            ),
            React.createElement('div', { className: 'modal-footer' },
                React.createElement('button', { className: 'modal-btn secondary', onClick: onReject }, Icons.cross, ' Reject'),
                React.createElement('button', { className: 'modal-btn primary', onClick: onApprove }, Icons.check, ' Approve')
            )
        )
    );
}

function HistoryView({ tasks, onSelectTask }) {
    if (tasks.length === 0) {
        return React.createElement('div', { className: 'empty-state' },
            React.createElement('div', { className: 'empty-state-icon' }, Icons.history),
            React.createElement('h2', null, 'No Task History'),
            React.createElement('p', null, 'Your completed tasks will appear here.')
        );
    }
    return React.createElement('div', { className: 'task-list' },
        tasks.map(task => React.createElement('div', { key: task.id, className: 'task-list-item', onClick: () => onSelectTask(task) },
            React.createElement('div', { className: `task-list-icon ${task.status}` }, task.status === 'completed' ? Icons.success : Icons.error),
            React.createElement('div', { className: 'task-list-content' },
                React.createElement('div', { className: 'task-list-title' }, task.description),
                React.createElement('div', { className: 'task-list-meta' }, formatTime(task.startedAt), ' • ', task.plan?.steps?.length || 0, ' steps')
            )
        ))
    );
}

function ConnectorsView() {
    const [connectors, setConnectors] = useState([
        { id: 'filesystem', name: 'File System', icon: Icons.folder, description: 'Read, write, and manage local files', connected: true },
        { id: 'browser', name: 'Browser', icon: Icons.browser, description: 'Automate web browsing with Playwright', connected: true },
        { id: 'shell', name: 'Terminal', icon: Icons.terminal, description: 'Execute shell commands safely', connected: true },
        { id: 'search', name: 'Web Search', icon: Icons.search, description: 'Search the web with DuckDuckGo', connected: true },
        { id: 'document', name: 'Documents', icon: Icons.document, description: 'Create Word, Excel, PDF documents', connected: true },
        { id: 'email', name: 'Email', icon: Icons.email, description: 'Draft and manage emails', connected: false }
    ]);
    const toggleConnector = (id) => { setConnectors(connectors.map(c => c.id === id ? { ...c, connected: !c.connected } : c)); };

    return React.createElement('div', { className: 'connectors-grid' },
        connectors.map(connector => React.createElement('div', { key: connector.id, className: 'connector-card' },
            React.createElement('div', { className: 'connector-header' },
                React.createElement('div', { className: 'connector-icon' }, connector.icon),
                React.createElement('div', { className: 'connector-name' }, connector.name),
                React.createElement('div', { className: `connector-status ${connector.connected ? 'connected' : 'disconnected'}` }, connector.connected ? 'Connected' : 'Disconnected')
            ),
            React.createElement('div', { className: 'connector-description' }, connector.description),
            React.createElement('button', { className: `connector-btn ${connector.connected ? 'connected' : ''}`, onClick: () => toggleConnector(connector.id) }, connector.connected ? 'Disconnect' : 'Connect')
        ))
    );
}

function SettingsView() {
    const [settings, setSettings] = useState({ safeModeEnabled: true, showProgress: true, notifyOnComplete: true, llmModel: 'qwen2.5-coder:7b' });
    const toggleSetting = (key) => { setSettings({ ...settings, [key]: !settings[key] }); };

    return React.createElement('div', { className: 'settings-view' },
        React.createElement('div', { className: 'settings-section' },
            React.createElement('h3', null, 'Execution'),
            React.createElement('div', { className: 'setting-item' },
                React.createElement('div', { className: 'setting-info' },
                    React.createElement('div', { className: 'setting-label' }, 'Safe Mode'),
                    React.createElement('div', { className: 'setting-description' }, 'Apply safe defaults to critical actions (draft instead of send)')
                ),
                React.createElement('div', { className: `toggle ${settings.safeModeEnabled ? 'active' : ''}`, onClick: () => toggleSetting('safeModeEnabled') }, React.createElement('div', { className: 'toggle-knob' }))
            ),
            React.createElement('div', { className: 'setting-item' },
                React.createElement('div', { className: 'setting-info' },
                    React.createElement('div', { className: 'setting-label' }, 'Show Progress Details'),
                    React.createElement('div', { className: 'setting-description' }, 'Display detailed tool calls and outputs during execution')
                ),
                React.createElement('div', { className: `toggle ${settings.showProgress ? 'active' : ''}`, onClick: () => toggleSetting('showProgress') }, React.createElement('div', { className: 'toggle-knob' }))
            ),
            React.createElement('div', { className: 'setting-item' },
                React.createElement('div', { className: 'setting-info' },
                    React.createElement('div', { className: 'setting-label' }, 'Notify on Complete'),
                    React.createElement('div', { className: 'setting-description' }, 'Show notification when task completes')
                ),
                React.createElement('div', { className: `toggle ${settings.notifyOnComplete ? 'active' : ''}`, onClick: () => toggleSetting('notifyOnComplete') }, React.createElement('div', { className: 'toggle-knob' }))
            )
        ),
        React.createElement('div', { className: 'settings-section' },
            React.createElement('h3', null, 'LLM Configuration'),
            React.createElement('div', { className: 'setting-item' },
                React.createElement('div', { className: 'setting-info' },
                    React.createElement('div', { className: 'setting-label' }, 'Model'),
                    React.createElement('div', { className: 'setting-description' }, 'Primary LLM model for reasoning')
                ),
                React.createElement('select', { style: { padding: '8px 12px', background: 'var(--bg-tertiary)', border: '1px solid var(--border)', borderRadius: 'var(--radius-md)', color: 'var(--text-primary)', fontSize: '13px' }, value: settings.llmModel, onChange: (e) => setSettings({ ...settings, llmModel: e.target.value }) },
                    React.createElement('option', { value: 'qwen2.5-coder:7b' }, 'qwen2.5-coder:7b (Primary)'),
                    React.createElement('option', { value: 'llama3.2:3b' }, 'llama3.2:3b (Fallback)'),
                    React.createElement('option', { value: 'deepseek-coder:6.7b' }, 'deepseek-coder:6.7b')
                )
            )
        ),
        React.createElement('div', { className: 'settings-section' },
            React.createElement('h3', null, 'About'),
            React.createElement('div', { style: { fontSize: '13px', color: 'var(--text-secondary)', lineHeight: '1.6' } },
                React.createElement('p', null, React.createElement('strong', null, 'Local Cowork'), ' v1.0.0'),
                React.createElement('p', null, 'A trusted desktop AI agent inspired by Claude Cowork.'),
                React.createElement('p', null, 'Runs locally with Ollama + LangGraph.'),
                React.createElement('p', { style: { marginTop: '12px', color: 'var(--text-tertiary)' } }, 'Built for DSR-AI-Lab')
            )
        )
    );
}

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(React.createElement(App));
