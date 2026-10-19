import React from 'react';
import {createRoot} from 'react-dom/client';
import App from './app/App';
import './styles/global.css';
// keep the loading mark on screen until it has filled completely (1 second after the page started)
const wait=Math.max(0,1000-Math.round(performance.now()));
window.setTimeout(()=>createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>),wait);
