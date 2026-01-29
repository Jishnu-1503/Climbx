// server.js - Complex production server matching frontend state management
require('dotenv').config();
const express = require('express');
const cors = require('cors');
const mongoose = require('mongoose');
const jwt = require('jsonwebtoken');
const { createServer } = require('http');
const { Server } = require('socket.io');
const Redis = require('ioredis');
const rateLimit = require('express-rate-limit');
const morgan = require('morgan');
const helmet = require('helmet');

const opportunityRoutes = require('./routes/opportunities');
const userRoutes = require('./routes/users');
const searchRoutes = require('./routes/search');
const realtimeRoutes = require('./routes/realtime');

const app = express();
const httpServer = createServer(app);
const io = new Server(httpServer, {
  cors: {
    origin: ['http://localhost:5173', 'https://climbx.vercel.app'],
    credentials: true
  }
});

// === PRODUCTION MIDDLEWARE ===
app.use(helmet());
app.use(morgan('combined'));
app.use(cors({
  origin: ['http://localhost:5173', 'https://climbx.vercel.app'],
  credentials: true
}));

// Rate limiting matching React Query retry logic
const apiLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 100,
  message: { error: 'Too many requests' },
  standardHeaders: true,
  legacyHeaders: false,
});

app.use('/api', apiLimiter);
app.use(express.json({ limit: '10mb' }));
app.use(express.urlencoded({ extended: true }));

// Redis caching for React Query cache matching
const redis = new Redis(process.env.REDIS_URL || 'redis://localhost:6379');

// MongoDB with retry logic
mongoose.connect(process.env.MONGODB_URI, {
  serverSelectionTimeoutMS: 5000,
}).then(() => console.log('✅ MongoDB Connected'));

// === ROUTES - EXACT FRONTEND CONTRACTS ===
app.use('/api/opportunities', opportunityRoutes);
app.use('/api/users', userRoutes);
app.use('/api/search', searchRoutes);
app.use('/api/realtime', realtimeRoutes);

// === SOCKET.IO - LIVE COUNTDOWN SYNC ===
io.on('connection', (socket) => {
  console.log('👤 User connected:', socket.id);
  
  // Send live opportunity updates to dashboard
  socket.on('join-dashboard', async (userId) => {
    socket.join(`dashboard-${userId}`);
    
    // Push updated timeLeft every 30s to match useCountdown hook
    const interval = setInterval(async () => {
      const opps = await redis.get(`dashboard:${userId}`);
      if (opps) socket.to(`dashboard-${userId}`).emit('opportunities-update', JSON.parse(opps));
    }, 30000);
    
    socket.on('disconnect', () => clearInterval(interval));
  });
});

// Health check matching Vercel
app.get('/api/health', (req, res) => res.json({ 
  status: 'healthy', 
  timestamp: new Date().toISOString(),
  redis: redis.status === 'ready',
  mongo: mongoose.connection.readyState === 1 
}));

const PORT = process.env.PORT || 3001;
httpServer.listen(PORT, () => {
  console.log(`🚀 ClimbX Backend + Socket.IO on port ${PORT}`);
});

module.exports = { app, io, redis };
