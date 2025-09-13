package com.windchill.indexer;

import java.util.List;

public class ClassMethodRecord {
    public final String pkg;
    public final String className;
    public final String methodName;
    public final String signature;
    public final String returnType;
    public final List<Param> params;
    public final List<String> exceptions;
    public final String superClass;
    public final String[] interfaces;
    public final String sourcePath;

    public ClassMethodRecord(String pkg, String className, String methodName, String signature, String returnType, List<Param> params, List<String> exceptions, String superClass, String[] interfaces, String sourcePath) {
        this.pkg = pkg;
        this.className = className;
        this.methodName = methodName;
        this.signature = signature;
        this.returnType = returnType;
        this.params = params;
        this.exceptions = exceptions;
        this.superClass = superClass;
        this.interfaces = interfaces;
        this.sourcePath = sourcePath;
    }
}

class Param {
    public final String name;
    public final String type;
    public Param(String name, String type) {
        this.name = name; this.type = type;
    }
}