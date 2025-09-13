package com.windchill.indexer;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.Base64;
import java.util.HashMap;
import java.util.Map;

public class Incremental {
    // Backward-compatible method (unused by new flow)
    public static JSONArray loadExisting(Path jsonl) {
        JSONArray arr = new JSONArray();
        if (!Files.exists(jsonl)) return arr;
        try {
            for (String line : Files.readAllLines(jsonl, StandardCharsets.UTF_8)) {
                if (line.trim().isEmpty()) continue;
                arr.put(new JSONObject(line));
            }
        } catch (Exception e) {
            // ignore
        }
        return arr;
    }

    // Lightweight map of id->_sha extracted line-by-line to reduce memory pressure
    public static Map<String, String> loadPrevShas(Path jsonl) {
        Map<String, String> map = new HashMap<>();
        if (!Files.exists(jsonl)) return map;
        try (BufferedReader br = Files.newBufferedReader(jsonl, StandardCharsets.UTF_8)) {
            String line;
            while ((line = br.readLine()) != null) {
                if (line.isBlank()) continue;
                // Fast-path extraction to avoid full JSON parse
                String id = extractJsonField(line, "id");
                String sha = extractJsonField(line, "_sha");
                if (id != null && sha != null) {
                    map.put(id, sha);
                }
            }
        } catch (IOException e) {
            // ignore partial failures
        }
        return map;
    }

    private static String extractJsonField(String json, String field) {
        // naive but effective for flat fields: "field":"value"
        String key = "\"" + field + "\"";
        int i = json.indexOf(key);
        if (i < 0) return null;
        int colon = json.indexOf(':', i + key.length());
        if (colon < 0) return null;
        int startQuote = json.indexOf('"', colon + 1);
        if (startQuote < 0) return null;
        int endQuote = startQuote;
        boolean escape = false;
        while (true) {
            endQuote = json.indexOf('"', endQuote + 1);
            if (endQuote < 0) return null;
            // count preceding backslashes
            int backslashes = 0;
            int k = endQuote - 1;
            while (k >= 0 && json.charAt(k) == '\\') { backslashes++; k--; }
            if (backslashes % 2 == 0) break; // even number -> not escaped quote
        }
        return json.substring(startQuote + 1, endQuote);
    }

    public static JSONArray filterUnchanged(JSONArray merged, JSONArray prior) {
        JSONArray out = new JSONArray();
        // build map id->sha
        java.util.Map<String,String> prev = new java.util.HashMap<>();
        for (int i=0;i<prior.length();i++) {
            JSONObject o = prior.getJSONObject(i);
            prev.put(o.getString("id"), o.optString("_sha", ""));
        }
        for (int i=0;i<merged.length();i++) {
            JSONObject o = merged.getJSONObject(i);
            String sha = sha256(o.getString("signature") + "|" + o.optString("doc_summary",""));
            if (!sha.equals(prev.getOrDefault(o.getString("id"), ""))) {
                o.put("_sha", sha);
                out.put(o);
            }
        }
        return out;
    }

    public static String sha256(String s) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest(s.getBytes(StandardCharsets.UTF_8));
            return Base64.getEncoder().encodeToString(d);
        } catch (Exception e) {
            return "";
        }
    }
}