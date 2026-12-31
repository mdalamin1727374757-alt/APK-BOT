using System;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;

// Unity -batchmode -quit -projectPath . -executeMethod BuildScript.Apk   (or .Aab)
// Needs a licensed Editor with Android Build Support and at least one scene in Build Settings.
public static class BuildScript
{
    public static void Apk() { Build("Build/app.apk", false); }
    public static void Aab() { Build("Build/app.aab", true); }

    static void Build(string output, bool bundle)
    {
        EditorUserBuildSettings.buildAppBundle = bundle;
        var scenes = Array.FindAll(EditorBuildSettings.scenes, s => s.enabled);
        var report = BuildPipeline.BuildPlayer(scenes, output, BuildTarget.Android, BuildOptions.None);
        if (report.summary.result != BuildResult.Succeeded)
        {
            Debug.LogError("Build failed with " + report.summary.totalErrors + " errors");
            EditorApplication.Exit(1);
        }
    }
}
