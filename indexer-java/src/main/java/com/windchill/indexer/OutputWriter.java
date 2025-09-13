package com.windchill.indexer;

import org.json.JSONArray;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;

public class OutputWriter {
    public static void appendJsonl(Path path, JSONArray arr) throws IOException {
        // Ensure parent directories exist
        if (path.getParent() != null) {
            Files.createDirectories(path.getParent());
        }
        // Open a buffered writer in append mode and stream each line
        try (BufferedWriter bw = Files.newBufferedWriter(
                path,
                StandardCharsets.UTF_8,
                StandardOpenOption.CREATE,
                StandardOpenOption.APPEND
        )) {
            for (int i = 0; i < arr.length(); i++) {
                bw.write(arr.getJSONObject(i).toString());
                bw.newLine();
            }
            bw.flush();
        }
    }
}