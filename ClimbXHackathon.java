import java.io.*;
import java.net.*;
import java.time.LocalDateTime;
import java.time.Duration;

import java.util.*;
import java.util.concurrent.ConcurrentHashMap;
import java.util.stream.Collectors;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpServer;

public class ClimbXHackathon {

    // =============================================================================
    // IN-MEMORY DATABASE - PURE JAVA
    // =============================================================================
    private static final Map<String, Opportunity> OPPORTUNITIES = new ConcurrentHashMap<>();
    private static final Map<String, UserProfile> USERS = new ConcurrentHashMap<>();
    private static final Map<String, Application> APPLICATIONS = new ConcurrentHashMap<>();

    // =============================================================================
    // DATA MODELS - EXACT FRONTEND MATCH
    // =============================================================================
    public static class Opportunity {
        public String id;
        public String title;
        public String shortDesc;
        public String platform;
        public String location;
        public String deadline;
        public String prize;
        public double successRate;
        public int applications;
        public List<String> skills;
        public String image;

        public transient TimeLeft timeLeft;

        public Opportunity(String id, String title, String shortDesc, String platform,
                String location, String deadline, String prize,
                double successRate, List<String> skills, String image) {
            this.id = id;
            this.title = title;
            this.shortDesc = shortDesc;
            this.platform = platform;
            this.location = location;
            this.deadline = deadline;
            this.prize = prize;
            this.successRate = successRate;
            this.applications = 0;
            this.skills = skills != null ? skills : new ArrayList<>();
            this.image = image;
        }

        public TimeLeft getTimeLeft() {
            try {
                LocalDateTime now = LocalDateTime.now();
                LocalDateTime deadlineTime = LocalDateTime.parse(this.deadline);
                Duration duration = Duration.between(now, deadlineTime);
                long totalMillis = Math.max(0, duration.toMillis());
                return new TimeLeft(
                        totalMillis,
                        totalMillis / 86400000,
                        (totalMillis / 3600000) % 24,
                        (totalMillis / 60000) % 60,
                        totalMillis <= 0);
            } catch (Exception e) {
                return new TimeLeft(0, 0, 0, 0, true);
            }
        }
    }

    public static class TimeLeft {
        public long total, days, hours, minutes;
        public boolean expired;

        public TimeLeft(long total, long days, long hours, long minutes, boolean expired) {
            this.total = total;
            this.days = days;
            this.hours = hours;
            this.minutes = minutes;
            this.expired = expired;
        }
    }

    public static class UserProfile {
        public String id, email, location;
        public List<String> skills;
        public double matchScore;

        public UserProfile(String id, String email, String location, List<String> skills) {
            this.id = id;
            this.email = email;
            this.location = location;
            this.skills = skills != null ? skills : new ArrayList<>();
            this.matchScore = 75 + skills.size() * 5;
        }
    }

    public static class Application {
        public String id, opportunityId, userId;
        public String appliedAt;

        public Application(String id, String opportunityId, String userId) {
            this.id = id;
            this.opportunityId = opportunityId;
            this.userId = userId;
            this.appliedAt = LocalDateTime.now().toString();
        }
    }

    // =============================================================================
    // MAIN APPLICATION - ZERO EXTERNAL DEPENDENCIES
    // =============================================================================
    public static void main(String[] args) throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress(3001), 0);

        // Seed demo data
        initDemoData();

        // API Routes
        server.createContext("/api/health", new HealthHandler());
        server.createContext("/api/opportunities", new OpportunitiesHandler());
        server.createContext("/api/opportunities/", new OpportunityDetailHandler());
        server.createContext("/api/opportunities/apply", new ApplyHandler());
        server.createContext("/api/users/profile", new ProfileHandler());
        server.createContext("/api/search", new SearchHandler());

        server.setExecutor(null);
        server.start();

        System.out.println("🚀 ClimbX Backend running at http://localhost:3001");
        System.out.println("✅ Health: http://localhost:3001/api/health");
        System.out.println("✅ Opportunities: http://localhost:3001/api/opportunities");
    }

    private static void initDemoData() {
        List<Opportunity> demos = Arrays.asList(
                new Opportunity(
                        "sih-tirupati-001",
                        "Smart India Hackathon 2026 - Tirupati",
                        "Government flagship hackathon - ₹2L prizes",
                        "SIH", "Tirupati",
                        "2026-02-01T23:59:59",
                        "₹2 Lakh + Internship",
                        92.5,
                        Arrays.asList("Java", "React", "Python"),
                        "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=400"),
                new Opportunity(
                        "devfolio-guntur-002",
                        "Devfolio ML Challenge - Guntur",
                        "Machine Learning hackathon with top companies",
                        "Devfolio", "Guntur",
                        "2026-01-31T18:00:00",
                        "₹50K Prize Pool",
                        87.2,
                        Arrays.asList("Python", "TensorFlow"),
                        "https://images.unsplash.com/photo-1677442136019-21780ecad995?w=400"),
                new Opportunity(
                        "internshala-embedded-003",
                        "Internshala Embedded Systems Challenge",
                        "6-month paid internship opportunity",
                        "Internshala", "Online",
                        "2026-02-04T23:59:59",
                        "₹25K/month x 6 months",
                        78.5,
                        Arrays.asList("Embedded C", "Arduino"),
                        "https://images.unsplash.com/photo-1618607491484-5b47a23c4a98?w=400"));

        demos.forEach(opp -> OPPORTUNITIES.put(opp.id, opp));
        System.out.println("✅ Seeded " + demos.size() + " demo opportunities");
    }

    // =============================================================================
    // HTTP HANDLERS - EXACT FRONTEND CONTRACTS
    // =============================================================================
    static class HealthHandler implements HttpHandler {
        public void handle(HttpExchange exchange) throws IOException {
            cors(exchange);
            String json = "{\"status\":\"healthy\",\"timestamp\":\"" +
                    LocalDateTime.now() +
                    "\",\"opportunities\":" + OPPORTUNITIES.size() +
                    ",\"uptime\":\"100%\"}";
            sendResponse(exchange, 200, json);
        }
    }

    static class OpportunitiesHandler implements HttpHandler {
        public void handle(HttpExchange exchange) throws IOException {
            cors(exchange);

            if ("GET".equals(exchange.getRequestMethod())) {
                Map<String, String> params = parseQuery(exchange.getRequestURI().getQuery());
                int page = Integer.parseInt(params.getOrDefault("page", "1"));
                int limit = Integer.parseInt(params.getOrDefault("limit", "20"));
                String skills = params.get("skills");
                String location = params.get("location");

                List<Opportunity> filtered = OPPORTUNITIES.values().stream()
                        .filter(opp -> {
                            TimeLeft tl = opp.getTimeLeft();
                            return !tl.expired &&
                                    (skills == null || opp.skills.stream()
                                            .anyMatch(s -> s.toLowerCase().contains(skills.toLowerCase())))
                                    &&
                                    (location == null || opp.location.toLowerCase().contains(location.toLowerCase()));
                        })
                        .sorted((a, b) -> Long.compare(b.getTimeLeft().total, a.getTimeLeft().total))
                        .collect(Collectors.toList());

                int total = filtered.size();
                List<Opportunity> pageResults = filtered.stream()
                        .skip((page - 1) * limit)
                        .limit(limit)
                        .peek(opp -> opp.timeLeft = opp.getTimeLeft())
                        .collect(Collectors.toList());

                String json = String.format(
                        "{\"opportunities\":%s,\"page\":%d,\"totalPages\":%d,\"hasMore\":%s,\"filtersApplied\":{\"skills\":\"%s\",\"location\":\"%s\"}}",
                        listToJson(pageResults), page, (int) Math.ceil((double) total / limit),
                        page * limit < total, skills != null ? skills : "", location != null ? location : "");
                sendResponse(exchange, 200, json);
            }
        }
    }

    static class OpportunityDetailHandler implements HttpHandler {
        public void handle(HttpExchange exchange) throws IOException {
            cors(exchange);
            String path = exchange.getRequestURI().getPath();
            String id = path.substring("/api/opportunities/".length());

            Opportunity opp = OPPORTUNITIES.get(id);
            if (opp == null) {
                sendResponse(exchange, 404, "{\"error\":\"Opportunity not found\"}");
                return;
            }

            opp.timeLeft = opp.getTimeLeft();
            String json = String.format(
                    "{\"id\":\"%s\",\"title\":\"%s\",\"shortDesc\":\"%s\",\"platform\":\"%s\",\"location\":\"%s\",\"deadline\":\"%s\",\"prize\":\"%s\",\"successRate\":%.1f,\"timeLeft\":%s}",
                    opp.id, opp.title, opp.shortDesc, opp.platform, opp.location, opp.deadline,
                    opp.prize, opp.successRate, timeLeftToJson(opp.timeLeft));
            sendResponse(exchange, 200, json);
        }
    }

    static class ApplyHandler implements HttpHandler {
        public void handle(HttpExchange exchange) throws IOException {
            cors(exchange);
            if ("POST".equals(exchange.getRequestMethod())) {
                String body = readRequestBody(exchange);
                Map<String, String> data = parseJson(body);

                String opportunityId = data.get("opportunityId");
                String userId = data.get("userId");

                Opportunity opp = OPPORTUNITIES.get(opportunityId);
                if (opp == null) {
                    sendResponse(exchange, 404, "{\"error\":\"Opportunity not found\"}");
                    return;
                }

                opp.applications++;
                String appId = UUID.randomUUID().toString();
                APPLICATIONS.put(appId, new Application(appId, opportunityId, userId));

                String json = String.format(
                        "{\"success\":true,\"message\":\"✅ Application tracked!\",\"opportunityId\":\"%s\",\"teamSize\":1,\"nextSteps\":[\"Check email\",\"Join WhatsApp\",\"Track status\"]}",
                        opportunityId);
                sendResponse(exchange, 200, json);
            }
        }
    }

    static class ProfileHandler implements HttpHandler {
        public void handle(HttpExchange exchange) throws IOException {
            cors(exchange);
            if ("POST".equals(exchange.getRequestMethod())) {
                String body = readRequestBody(exchange);
                Map<String, String> data = parseJson(body);

                String email = data.get("email");
                String location = data.get("location");
                String[] skillsArray = data.get("skills").split(",");

                UserProfile user = new UserProfile(
                        UUID.randomUUID().toString(), email, location,
                        Arrays.asList(skillsArray));
                USERS.put(user.id, user);

                List<Opportunity> recs = OPPORTUNITIES.values().stream()
                        .filter(opp -> !opp.getTimeLeft().expired)
                        .peek(opp -> opp.timeLeft = opp.getTimeLeft())
                        .limit(5)
                        .collect(Collectors.toList());

                String json = String.format(
                        "{\"success\":true,\"user\":{\"id\":\"%s\",\"email\":\"%s\",\"location\":\"%s\",\"matchScore\":%.0f,\"skills\":%s},\"recommendations\":%s,\"token\":\"mock-token\"}",
                        user.id, user.email, user.location, user.matchScore,
                        arrayToJson(user.skills), listToJson(recs));
                sendResponse(exchange, 200, json);
            }
        }
    }

    static class SearchHandler implements HttpHandler {
        public void handle(HttpExchange exchange) throws IOException {
            cors(exchange);
            if ("GET".equals(exchange.getRequestMethod())) {
                Map<String, String> params = parseQuery(exchange.getRequestURI().getQuery());
                String q = params.get("q");

                List<Opportunity> results = OPPORTUNITIES.values().stream()
                        .filter(opp -> !opp.getTimeLeft().expired)
                        .filter(opp -> q == null ||
                                opp.title.toLowerCase().contains(q.toLowerCase()) ||
                                opp.skills.stream().anyMatch(s -> s.toLowerCase().contains(q.toLowerCase())))
                        .peek(opp -> opp.timeLeft = opp.getTimeLeft())
                        .limit(20)
                        .collect(Collectors.toList());

                String json = String.format(
                        "{\"opportunities\":%s,\"query\":\"%s\",\"resultsCount\":%d}",
                        listToJson(results), q != null ? q : "", results.size());
                sendResponse(exchange, 200, json);
            }
        }
    }

    // =============================================================================
    // UTILITY METHODS
    // =============================================================================
    private static void cors(HttpExchange exchange) {
        exchange.getResponseHeaders().put("Access-Control-Allow-Origin",
                Arrays.asList("http://localhost:5173", "https://climbx.vercel.app"));
        exchange.getResponseHeaders().put("Access-Control-Allow-Methods",
                Arrays.asList("GET, POST, PUT, DELETE, OPTIONS"));
        exchange.getResponseHeaders().put("Access-Control-Allow-Headers",
                Arrays.asList("Content-Type"));
    }

    private static void sendResponse(HttpExchange exchange, int status, String response) throws IOException {
        exchange.getResponseHeaders().put("Content-Type", Arrays.asList("application/json"));
        exchange.sendResponseHeaders(status, response.getBytes().length);
        OutputStream os = exchange.getResponseBody();
        os.write(response.getBytes());
        os.close();
    }

    private static String readRequestBody(HttpExchange exchange) throws IOException {
        InputStreamReader isr = new InputStreamReader(exchange.getRequestBody(), "utf-8");
        BufferedReader br = new BufferedReader(isr);
        StringBuilder sb = new StringBuilder();
        String line;
        while ((line = br.readLine()) != null) {
            sb.append(line);
        }
        return sb.toString();
    }

    private static Map<String, String> parseQuery(String query) {
        Map<String, String> params = new HashMap<>();
        if (query != null) {
            String[] pairs = query.split("&");
            for (String pair : pairs) {
                String[] keyValue = pair.split("=");
                if (keyValue.length == 2) {
                    params.put(keyValue[0], keyValue[1]);
                }
            }
        }
        return params;
    }

    private static Map<String, String> parseJson(String json) {
        // Simple JSON parser for demo
        Map<String, String> result = new HashMap<>();
        json = json.replaceAll("[{}\"]", "");
        String[] pairs = json.split(",");
        for (String pair : pairs) {
            String[] keyValue = pair.split(":");
            if (keyValue.length == 2) {
                result.put(keyValue[0].trim(), keyValue[1].trim());
            }
        }
        return result;
    }

    private static String listToJson(List<?> list) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < list.size(); i++) {
            sb.append(objectToJson((Opportunity) list.get(i)));
            if (i < list.size() - 1)
                sb.append(",");
        }
        return sb.append("]").toString();
    }

    private static String objectToJson(Opportunity opp) {
        return String.format(
                "{\"id\":\"%s\",\"title\":\"%s\",\"shortDesc\":\"%s\",\"platform\":\"%s\",\"location\":\"%s\",\"deadline\":\"%s\",\"prize\":\"%s\",\"successRate\":%.1f,\"applications\":%d,\"skills\":%s,\"image\":\"%s\",\"timeLeft\":%s}",
                opp.id, opp.title, opp.shortDesc, opp.platform, opp.location, opp.deadline,
                opp.prize, opp.successRate, opp.applications, arrayToJson(opp.skills),
                opp.image, timeLeftToJson(opp.timeLeft));
    }

    private static String arrayToJson(List<String> array) {
        StringBuilder sb = new StringBuilder("[");
        for (int i = 0; i < array.size(); i++) {
            sb.append("\"").append(array.get(i)).append("\"");
            if (i < array.size() - 1)
                sb.append(",");
        }
        return sb.append("]").toString();
    }

    private static String timeLeftToJson(TimeLeft tl) {
        return String.format(
                "{\"total\":%d,\"days\":%d,\"hours\":%d,\"minutes\":%d,\"expired\":%s}",
                tl.total, tl.days, tl.hours, tl.minutes, tl.expired);
    }
}
