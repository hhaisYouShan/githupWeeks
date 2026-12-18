import express from 'express';
import cors from 'cors';
import reportRoutes from './routes/report.routes';
import tagRoutes from './routes/tag.routes';
import projectRoutes from './routes/project.routes';

const app = express();
const PORT = process.env.PORT || 4321;

app.use(cors());
app.use(express.json({ limit: '10mb' }));

app.use('/api/reports', reportRoutes);
app.use('/api/tags', tagRoutes);
app.use('/api/projects', projectRoutes);

app.get('/api/health', (_req, res) => {
  res.json({ status: 'ok' });
});

app.listen(PORT, () => {
  console.log(`Server running at http://localhost:${PORT}`);
});
