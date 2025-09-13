package com.windchill.indexer;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

public class WindchillIndexer {
    public static void main(String[] args) throws Exception {
        if (args.length < 2) {
            System.err.println("Usage: java -jar indexer-java.jar <libDir> <apiDir> [outDir]");
            System.exit(1);
        }
        Path libDir = Paths.get(args[0]);
        Path apiDir = Paths.get(args[1]);
        Path outDir = args.length >=3 ? Paths.get(args[2]) : Paths.get(".");
        Files.createDirectories(outDir);

        // Discover JARs and HTML entry
        List<Path> jars = FileDiscovery.findJars(libDir);
        System.out.println("Discovered jars: " + jars.size());

        // Parse JARs -> class/method metadata
        List<ClassMethodRecord> jarRecords = JarAnalyzer.analyzeJars(jars);
        System.out.println("JAR classes: " + jarRecords.stream().map(r -> r.pkg + "." + r.className).distinct().count());
        System.out.println("JAR methods: " + jarRecords.size());

        // Parse HTML docs
        Path indexHtml = apiDir.resolve("index.html");
        Map<String, DocRecord> docs = HtmlDocParser.parseDocs(indexHtml);
        System.out.println("Parsed doc classes: " + docs.size());

        // Merge and stream write in batches to reduce heap
        Path jsonl = outDir.resolve("windchill_api_index.jsonl");
        Map<String,String> prevShas = Incremental.loadPrevShas(jsonl);

        int batchSize = 5000;
        JSONArray batch = new JSONArray();
        int newCount = 0;
        int processed = 0;

        for (ClassMethodRecord r : jarRecords) {
            processed++;
            String fqcn = (r.pkg.isEmpty()?"":r.pkg+".") + r.className;
            DocRecord dr = docs.getOrDefault(fqcn, null);
            JSONObject o = new JSONObject();
            String id = r.className + "_" + r.methodName + "_" + Math.abs(r.signature.hashCode());
            o.put("id", id);
            o.put("package", r.pkg);
            o.put("class", r.className);
            o.put("method", r.methodName);
            o.put("signature", r.signature);
            o.put("return_type", r.returnType);
            org.json.JSONArray params = new org.json.JSONArray();
            for (Param p : r.params) {
                org.json.JSONObject pj = new org.json.JSONObject(); pj.put("name", p.name); pj.put("type", p.type); params.put(pj);
            }
            o.put("params", params);
            o.put("doc_summary", dr!=null && dr.docSummary!=null && !dr.docSummary.isEmpty() ? dr.docSummary : "N/A");
            o.put("module", dr!=null? dr.module : "");
            org.json.JSONArray resp = new org.json.JSONArray();
            if (dr!=null) {
                for (int i=0; i<Math.min(3, dr.responsibilities.size()); i++) resp.put(dr.responsibilities.get(i));
            }
            o.put("responsibilities", resp);
            o.put("example_snippet", dr!=null? dr.exampleSnippet : "");
            org.json.JSONArray see = new org.json.JSONArray();
            if (dr!=null) for (String s : dr.seeAlso) see.put(s);
            o.put("see_also", see);
            org.json.JSONArray sourceType = new org.json.JSONArray();
            sourceType.put("jar"); if (dr!=null) sourceType.put("doc");
            o.put("source_type", sourceType);
            o.put("source_path", r.sourcePath + (dr!=null? (" | " + dr.sourcePath):""));
            // extras
            o.put("exceptions", r.exceptions);
            o.put("superclass", r.superClass==null?"":r.superClass);
            o.put("interfaces", r.interfaces);

            // incremental check
            String sha = Incremental.sha256(o.getString("signature") + "|" + o.optString("doc_summary",""));
            String prevSha = prevShas.getOrDefault(o.getString("id"), "");
            if (!sha.equals(prevSha)) {
                o.put("_sha", sha);
                batch.put(o);
                newCount++;
            }

            if (batch.length() >= batchSize) {
                OutputWriter.appendJsonl(jsonl, batch);
                batch = new JSONArray();
                System.out.println("Wrote batch. Processed=" + processed + ", new/updated=" + newCount);
            }
        }
        if (batch.length() > 0) {
            OutputWriter.appendJsonl(jsonl, batch);
        }

        // Write summary
        org.json.JSONObject summary = Reporter.summarize(jars, jarRecords, null, null, HtmlDocParser.getErrors());
        summary.put("indexed_count", newCount);
        Files.writeString(outDir.resolve("windchill_index_summary.json"), summary.toString(2), StandardCharsets.UTF_8);

        System.out.println("Done. New/updated records: " + newCount);
    }
}