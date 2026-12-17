import './main.css';

import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';

import DataViewer from './DataViewer/DataViewer';

createRoot(document.querySelector('#root')).render(
  <BrowserRouter>
    <DataViewer />
  </BrowserRouter>,
);
