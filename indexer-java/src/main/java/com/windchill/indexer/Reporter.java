package com.windchill.indexer;

import org.json.JSONArray;
import org.json.JSONObject;

import java.nio.file.Path;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public class Reporter {
    public static JSONObject summarize(List<Path> jars, List<ClassMethodRecord> jarRecords, JSONArray merged, JSONArray newOnes, List<String> errors) {
        Set<String> classes = new HashSet<>();
        Set<String> methods = new HashSet<>();
        for (ClassMethodRecord r : jarRecords) {
            classes.add(r.pkg + "." + r.className);
            methods.add(r.className + "." + r.methodName + ":" + r.signature);
        }
        JSONObject s = new JSONObject();
        s.put("total_jars", jars != null ? jars.size() : 0);
        s.put("total_classes", classes.size());
        s.put("total_methods", methods.size());
        s.put("total_chunks", 0); // Filled by Python part later
        s.put("indexed_count", newOnes != null ? newOnes.length() : 0);
        s.put("errors", errors != null ? errors : List.of());
        return s;
    }
}