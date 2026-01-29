// models/Opportunity.js - EXACT OpportunityCard.jsx props interface
const mongoose = require('mongoose');

const opportunitySchema = new mongoose.Schema({
  // DIRECT MATCH TO FRONTEND Opportunity type
  id: { type: String, required: true, unique: true, index: true },
  title: { type: String, required: true, maxlength: 200 },
  description: { type: String, maxlength: 500 },
  shortDesc: { type: String, maxlength: 120 }, // Hero text for cards
  
  // Matches OpportunityCard platform badge
  platform: { 
    type: String, 
    enum: ['Devfolio', 'Devpost', 'Internshala', 'SIH', 'Unstop', 'College', 'WhatsApp'],
    index: true 
  },
  
  // Location autocomplete field for ProfileMatcher
  location: { 
    type: String, 
    index: true,
    enum: ['Tirupati', 'Guntur', 'Online', 'Hyderabad', 'Chennai', 'Bangalore', 'Delhi']
  },
  
  // Countdown hook data
  deadline: { type: Date, required: true, index: true },
  applyBy: Date, // Early bird deadline
  
  // Success predictor badge data
  prize: String,
  prizePool: Number, // ₹50000
  successRate: { type: Number, min: 0, max: 100, default: 75 },
  applications: { type: Number, default: 0 },
  minTeamSize: Number,
  maxTeamSize: Number,
  
  // ProfileMatcher skill tags - EXACT frontend array format
  skills: [{
    name: String, // "Java", "React", "Embedded"
    level: { type: String, enum: ['beginner', 'intermediate', 'advanced'] },
    weight: { type: Number, min: 0, max: 1 }
  }],
  
  // Card hover animations data
  image: String,
  banner: String,
  organizers: [String],
  
  // SearchEngine.jsx fuzzy matching fields
  slug: String,
  keywords: [String],
  
  // Analytics for dashboard
  views: { type: Number, default: 0 },
  clicks: { type: Number, default: 0 },
  scrapedAt: { type: Date, default: Date.now }
}, {
  timestamps: true
});

// VIRTUAL FIELDS - MATCHES FRONTEND COUNTDOWN LOGIC
opportunitySchema.virtual('timeLeft').get(function() {
  const now = new Date();
  const diff = this.deadline - now;
  return {
    total: Math.max(0, diff),
    days: Math.floor(diff / (1000 * 60 * 60 * 24)),
    hours: Math.floor((diff % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60)),
    minutes: Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60)),
    expired: diff <= 0
  };
});

// Match score calculation for ProfileMatcher
opportunitySchema.methods.calculateMatchScore = function(userProfile) {
  let score = 0;
  let totalWeight = 0;
  
  // Skill matching (exact frontend algorithm)
  this.skills.forEach(skill => {
    const userSkill = userProfile.skills.find(s => s.name === skill.name);
    if (userSkill) {
      score += skill.weight * (userSkill.level === skill.level ? 1 : 0.7);
      totalWeight += skill.weight;
    }
  });
  
  // Location bonus
  if (this.location === userProfile.location) score += 20;
  
  return totalWeight > 0 ? Math.round((score / totalWeight) * 80) + 20 : 50;
};

// Indexes for React Query pagination + search
opportunitySchema.index({ skills: 1, location: 1 });
opportunitySchema.index({ deadline: 1 });
opportunitySchema.index({ platform: 1, successRate: -1 });

module.exports = mongoose.model('Opportunity', opportunitySchema);
