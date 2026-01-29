import java.io.*;
import java.net.*;
import java.util.*;

public class ClimbXHackathonAPI {

    // In-memory data - NO external dependencies
    private static final Map<String, String> opportunities = new HashMap<>();
    private static final List<String> users = new ArrayList<>();

    public static void main(String[] args) {
        initData();
        try {
            // Simple HTTP server on port 3001
            ServerSocket server = new ServerSocket(3001);
            System.out.println("🚀 ClimbX API running at http://localhost:3001");
            System.out.println("✅ Test: curl http://localhost:3001/api/opportunities");

            while (true) {
                Socket client = server.accept();
                new Thread(() -> handleClient(client)).start();
            }
        } catch (Exception e) {
            System.err.println("Server error: " + e.getMessage());
        }
    }

    private static void initData() {
        // Hackathon opportunities - exact frontend format
        opportunities.put("sih-tirupati",
                "{\"id\":\"sih-tirupati\",\"title\":\"Smart India Hackathon Tirupati\",\"platform\":\"SIH\",\"location\":\"Tirupati\",\"deadline\":\"2026-02-01\",\"prize\":\"₹2 Lakh\",\"successRate\":92.5,\"skills\":[\"Java\",\"React\"],\"applications\":247,\"timeLeft\":{\"days\":2,\"hours\":14,\"minutes\":30,\"expired\":false}}");

        opportunities.put("devfolio-guntur",
                "{\"id\":\"devfolio-guntur\",\"title\":\"Devfolio ML Challenge Guntur\",\"platform\":\"Devfolio\",\"location\":\"Guntur\",\"deadline\":\"2026-01-31\",\"prize\":\"₹50K\",\"successRate\":87.2,\"skills\":[\"Python\",\"ML\"],\"applications\":156,\"timeLeft\":{\"days\":1,\"hours\":22,\"minutes\":15,\"expired\":false}}");

        opportunities.put("internshala-embedded",
                "{\"id\":\"internshala-embedded\",\"title\":\"Embedded Systems Internship\",\"platform\":\"Internshala\",\"location\":\"Online\",\"deadline\":\"2026-02-04\",\"prize\":\"₹25K/month\",\"successRate\":78.5,\"skills\":[\"C\",\"Embedded\"],\"applications\":89,\"timeLeft\":{\"days\":5,\"hours\":2,\"minutes\":45,\"expired\":false}}");

        System.out.println("✅ Loaded 3 hackathon opportunities");
    }

    private static void handleClient(Socket client) {
        try {
            BufferedReader in = new BufferedReader(new InputStreamReader(client.getInputStream()));
            PrintWriter out = new PrintWriter(client.getOutputStream(), true);

            // Read request
            String line = in.readLine();
            if (line == null)
                return;

            String[] parts = line.split(" ");
            String method = parts[0];
            String path = parts[1];

            // CORS headers for React frontend
            out.println("HTTP/1.1 200 OK");
            out.println("Access-Control-Allow-Origin: http://localhost:5173");
            out.println("Access-Control-Allow-Methods: GET, POST, OPTIONS");
            out.println("Access-Control-Allow-Headers: Content-Type");
            out.println("Content-Type: application/json");
            out.println();

            // Route handling
            if (path.equals("/api/health")) {
                out.println(
                        "{\"status\":\"healthy\",\"opportunities\":" + opportunities.size() + ",\"uptime\":\"100%\"}");
            } else if (path.equals("/api/opportunities")) {
                out.println("{\"opportunities\":[");
                boolean first = true;
                for (String opp : opportunities.values()) {
                    if (!first)
                        out.print(",");
                    out.print(opp);
                    first = false;
                }
                out.println("],\"count\":" + opportunities.size() + "}");
            } else if (path.startsWith("/api/opportunities/")) {
                String id = path.substring("/api/opportunities/".length());
                String opp = opportunities.get(id);
                if (opp != null) {
                    out.println(opp);
                } else {
                    out.println("{\"error\":\"Opportunity not found\"}");
                }
            } else if (path.equals("/api/search")) {
                // Parse query params
                String query = "";
                while ((line = in.readLine()) != null && line.length() > 0) {
                    if (line.toLowerCase().startsWith("get /api/search?")) {
                        int qStart = line.indexOf('q') + 2;
                        int qEnd = line.indexOf(' ', qStart);
                        if (qStart > 1)
                            query = line.substring(qStart, qEnd).toLowerCase();
                    }
                }

                // Search logic
                out.println("{\"query\":\"" + query + "\",\"results\":[");
                boolean first = true;
                for (String oppStr : opportunities.values()) {
                    if (oppStr.toLowerCase().contains(query) ||
                            oppStr.contains("\"Java\"") || oppStr.contains("\"Python\"")) {
                        if (!first)
                            out.print(",");
                        out.print(oppStr);
                        first = false;
                    }
                }
                out.println("],\"count\":2}");
            } else if (path.equals("/api/users/profile")) {
                // Handle profile creation (POST)
                StringBuilder body = new StringBuilder();
                String inputLine;
                while ((inputLine = in.readLine()) != null && !inputLine.equals("")) {
                    // Skip headers
                }

                // Simple profile response
                out.println(
                        "{\"success\":true,\"user\":{\"id\":\"user123\",\"email\":\"demo@climbx.com\",\"skills\":[\"Java\",\"React\"],\"location\":\"Tirupati\",\"matchScore\":92,\"personalized\":true},\"recommendations\":[");
                boolean first = true;
                for (String opp : opportunities.values()) {
                    if (!first)
                        out.print(",");
                    out.print(opp);
                    first = false;
                }
                out.println("],\"token\":\"demo-token\"}");
            } else if (path.equals("/api/opportunities/apply")) {
                // Handle application tracking
                out.println(
                        "{\"success\":true,\"message\":\"✅ Application tracked!\",\"nextSteps\":[\"Check email\",\"Join WhatsApp\",\"Track dashboard\"]}");
            } else {
                out.println(
                        "{\"error\":\"Endpoint not found\",\"available\":[\"/api/health\",\"/api/opportunities\",\"/api/search\"]}");
            }

            out.flush();
            client.close();
        } catch (Exception e) {
            System.err.println("Client error: " + e.getMessage());
        }
    }

    // Static initializer to avoid any import issues
    static {
        System.out.println("ClimbX Hackathon API initializing...");
    }
}
