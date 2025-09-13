package com.windchill.indexer;

import org.jsoup.Jsoup;
import org.jsoup.nodes.Document;
import org.jsoup.nodes.Element;
import org.jsoup.select.Elements;

import java.io.File;
import java.io.IOException;
import java.nio.file.Path;
import java.util.*;

public class HtmlDocParser {
    private static final List<String> errors = new ArrayList<>();

    public static Map<String, DocRecord> parseDocs(Path indexHtml) throws IOException {
        Map<String, DocRecord> result = new HashMap<>();
        File idx = indexHtml.toFile();
        Document doc = Jsoup.parse(idx, "UTF-8");
        // Discover links from index page: follow package and class links
        Set<String> visited = new HashSet<>();
        Deque<File> toVisit = new ArrayDeque<>();

        // index.html may contain frames or links to allclasses/index
        Elements links = doc.select("a[href]");
        for (Element a : links) {
            String href = a.attr("href");
            if (href.endsWith(".html")) {
                File f = new File(idx.getParentFile(), href);
                if (f.exists()) toVisit.add(f);
            }
        }
        // Also scan the api directory recursively
        File apiRoot = idx.getParentFile();
        scanDir(apiRoot, toVisit);

        while (!toVisit.isEmpty()) {
            File f = toVisit.poll();
            if (!visited.add(f.getAbsolutePath())) continue;
            if (!f.getName().endsWith(".html")) continue;
            try {
                Document d = Jsoup.parse(f, "UTF-8");
                // Heuristic: identify class page by presence of .typeName or header with package and class
                Element title = d.selectFirst("h1.title, h1.class-title, .typeName, .header h1, header h1");
                if (title != null) {
                    // try get package and class
                    String className = null;
                    String pkg = null;
                    Element pkgEl = d.selectFirst("div.subTitle, .package-name, .header .subTitle");
                    if (pkgEl != null) pkg = pkgEl.text();
                    className = title.text().replace("Class ", "").trim();

                    if (className != null && !className.isEmpty()) {
                        DocRecord rec = result.computeIfAbsent((pkg==null?"":pkg)+"."+className, k -> new DocRecord());
                        rec.pkg = pkg==null?"":pkg;
                        rec.className = className;
                        // summary
                        Element sum = d.selectFirst("div.description, .block, .summary, #class-description, #description");
                        if (sum != null) rec.docSummary = sum.text();
                        // responsibilities: take first 3 li
                        Elements lis = d.select("ul li");
                        for (int i=0; i<Math.min(3, lis.size()); i++) rec.responsibilities.add(lis.get(i).text());
                        // example snippet
                        Element pre = d.selectFirst("pre");
                        if (pre != null) rec.exampleSnippet = pre.text();
                        // see also
                        Elements see = d.select("a:matches((?i)see also), .seeAlso a");
                        for (Element s : see) rec.seeAlso.add(s.text());
                        rec.sourcePath = apiRoot.toPath().relativize(f.toPath()).toString();
                    }

                    // methods table extraction
                    Elements methodSummary = d.select("#method.summary, #methodSummary, .memberSummary, table.memberSummary");
                    for (Element table : methodSummary) {
                        Elements rows = table.select("tr");
                        for (Element tr : rows) {
                            Elements cols = tr.select("td");
                            if (cols.size() >= 2) {
                                String returnType = cols.first().text();
                                Element nameEl = cols.get(1).selectFirst("a");
                                if (nameEl == null) continue;
                                String mName = nameEl.text();
                                String sigText = cols.get(1).text();
                                DocMethod dm = new DocMethod();
                                dm.methodName = mName;
                                dm.returnType = returnType;
                                dm.signature = sigText;
                                // params heuristic: inside parentheses
                                int l = sigText.indexOf('(');
                                int r = sigText.indexOf(')');
                                if (l>=0 && r>l) {
                                    String inside = sigText.substring(l+1, r).trim();
                                    if (!inside.isEmpty()) {
                                        String[] parts = inside.split(",");
                                        for (String p : parts) {
                                            String[] toks = p.trim().split("\\s+");
                                            if (toks.length>=1) {
                                                String type = toks[0];
                                                String name = toks.length>=2 ? toks[1] : "param";
                                                dm.params.add(new Param(name, type));
                                            }
                                        }
                                    }
                                }
                                String key = (result.containsKey((pkg==null?"":pkg)+"."+className))? (pkg==null?"":pkg)+"."+className : className;
                                DocRecord rec = result.computeIfAbsent(key, k -> new DocRecord());
                                rec.methods.add(dm);
                            }
                        }
                    }
                }
            } catch (Exception ex) {
                errors.add("Failed to parse: " + f + " => " + ex.getMessage());
            }
        }
        return result;
    }

    private static void scanDir(File dir, Deque<File> toVisit) {
        File[] files = dir.listFiles();
        if (files == null) return;
        for (File f : files) {
            if (f.isDirectory()) scanDir(f, toVisit);
            else if (f.getName().endsWith(".html")) toVisit.add(f);
        }
    }

    public static List<String> getErrors() { return errors; }
}

class DocRecord {
    String pkg = "";
    String className = "";
    String docSummary = "";
    String module = "";
    List<String> responsibilities = new ArrayList<>();
    String exampleSnippet = "";
    List<String> seeAlso = new ArrayList<>();
    List<DocMethod> methods = new ArrayList<>();
    String sourcePath = "";
}

class DocMethod {
    String methodName;
    String signature;
    String returnType;
    List<Param> params = new ArrayList<>();
}