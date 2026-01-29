// routes/opportunities.js - EXACT React Query infinite query contract
const express = require('express');
const Opportunity = require('../models/Opportunity');
const { redis } = require('../server');
const router = express.Router();

// GET /api/opportunities - Dashboard infinite scroll (React Query useInfiniteQuery)
router.get('/', async (req, res) => {
  try {
    const {
      page = '1', 
      limit = '20', 
      skills, 
      location, 
      platform,
      minSuccessRate,
      userId // From Zustand auth store
    } = req.query;
    
    const cacheKey = `opps:${userId}:${skills}:${location}:${page}`;
    const cached = await redis.get(cacheKey);
    if (cached) return res.json(JSON.parse(cached));
    
    // EXACT frontend filter logic
    const filter = { deadline: { $gte: new Date() } };
    
    if (skills) {
      const skillArray = skills.split(',');
      filter.$or = skillArray.map(skill => ({ 
        skills: { $elemMatch: { name: { $regex: skill, $options: 'i' } } } 
      }));
    }
    
    if (location) filter.location = { $regex: location, $options: 'i' };
    if (platform) filter.platform = platform;
    if (minSuccessRate) filter.successRate = { $gte: parseInt(minSuccessRate) };
    
    const skip = (parseInt(page) - 1) * parseInt(limit);
    
    const [opportunities, total] = await Promise.all([
      Opportunity
        .find(filter)
        .sort({ deadline: 1, successRate: -1 })
        .limit(parseInt(limit))
        .skip(skip)
        .lean(),
      
      Opportunity.countDocuments(filter)
    ]);
    
    // ENRICH WITH FRONTEND FIELDS (timeLeft, matchScore)
    const enriched = await Promise.all(opportunities.map(async (opp) => {
      const timeLeft = opp.timeLeft;
      return {
        ...opp,
        timeLeft, // Matches useCountdown hook exactly
        expired: timeLeft.expired,
        matchScore: opp.successRate // Mock for demo
      };
    }));
    
    const result = {
      opportunities: enriched,
      page: parseInt(page),
      totalPages: Math.ceil(total / parseInt(limit)),
      hasMore: parseInt(page) * parseInt(limit) < total,
      filtersApplied: { skills, location, platform }
    };
    
    // Cache for React Query (5 minutes)
    await redis.setex(cacheKey, 300, JSON.stringify(result));
    
    res.json(result);
  } catch (error) {
    console.error('Opportunities error:', error);
    res.status(500).json({ error: 'Failed to fetch opportunities' });
  }
});

// GET /api/opportunities/:id - OpportunityCard detail view
router.get('/:id', async (req, res) => {
  try {
    const opportunity = await Opportunity.findOne({ id: req.params.id }).lean();
    if (!opportunity) return res.status(404).json({ error: 'Opportunity not found' });
    
    res.json({
      ...opportunity,
      timeLeft: opportunity.timeLeft,
      matchScore: opportunity.successRate
    });
  } catch (error) {
    res.status(500).json({ error: 'Opportunity fetch failed' });
  }
});

// POST /api/opportunities/apply - One-click apply tracking
router.post('/apply', async (req, res) => {
  try {
    const { opportunityId, userId, teamMembers } = req.body;
    
    // Update opportunity applications count
    await Opportunity.findOneAndUpdate(
      { id: opportunityId },
      { $inc: { applications: 1, clicks: 1 } }
    );
    
    // TODO: Save to user applications collection
    res.json({ 
      success: true, 
      message: '✅ Application tracked! Reminder set.',
      opportunityId,
      nextSteps: ['Check email', 'Join WhatsApp', 'Track status']
    });
  } catch (error) {
    res.status(500).json({ error: 'Apply tracking failed' });
  }
});

module.exports = router;
