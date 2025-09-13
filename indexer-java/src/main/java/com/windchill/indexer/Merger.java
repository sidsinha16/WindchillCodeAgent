package com.windchill.indexer;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.*;

public class Merger {
    public static JSONArray merge(List<ClassMethodRecord> jar, Map<String, DocRecord> docs) {
        JSONArray arr = new JSONArray();
        for (ClassMethodRecord r : jar) {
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
            JSONArray params = new JSONArray();
            for (Param p : r.params) {
                JSONObject pj = new JSONObject(); pj.put("name", p.name); pj.put("type", p.type); params.put(pj);
            }
            o.put("params", params);
            o.put("doc_summary", dr!=null && dr.docSummary!=null && !dr.docSummary.isEmpty() ? dr.docSummary : "N/A");
            o.put("module", dr!=null? dr.module : "");
            JSONArray resp = new JSONArray();
            if (dr!=null) {
                for (int i=0; i<Math.min(3, dr.responsibilities.size()); i++) resp.put(dr.responsibilities.get(i));
            }
            o.put("responsibilities", resp);
            o.put("example_snippet", dr!=null? dr.exampleSnippet : "");
            JSONArray see = new JSONArray();
            if (dr!=null) for (String s : dr.seeAlso) see.put(s);
            o.put("see_also", see);
            JSONArray sourceType = new JSONArray();
            sourceType.put("jar"); if (dr!=null) sourceType.put("doc");
            o.put("source_type", sourceType);
            o.put("source_path", r.sourcePath + (dr!=null? (" | " + dr.sourcePath):""));
            // extras
            o.put("exceptions", r.exceptions);
            o.put("superclass", r.superClass==null?"":r.superClass);
            o.put("interfaces", r.interfaces);

            arr.put(o);
        }
        return arr;
    }
}