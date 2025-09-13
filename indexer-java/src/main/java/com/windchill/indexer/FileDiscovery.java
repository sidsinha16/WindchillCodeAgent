package com.windchill.indexer;

import java.io.IOException;
import java.nio.file.*;
import java.util.ArrayList;
import java.util.List;

public class FileDiscovery {
    public static List<Path> findJars(Path libDir) throws IOException {
        List<Path> jars = new ArrayList<>();
        try (var walk = Files.walk(libDir)) {
            walk.filter(p -> p.toString().endsWith(".jar")).forEach(jars::add);
        }
        return jars;
    }
}