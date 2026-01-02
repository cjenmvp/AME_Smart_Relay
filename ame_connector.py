import os
import subprocess
import tempfile
import logging
import config

def add_file_to_ame_queue(file_path):
    """
    Creates a temporary JSX script to add the file to the AME queue and immediately processes it.
    """
    try:
        # Define output path (mirroring source filename to output directory)
        filename = os.path.basename(file_path)
        output_path = config.OUTPUT_DIR # The script handles the full path construction
        
        # Create the ExtendScript logic
        jsx_content = create_ame_job_script(file_path, output_path, config.PRESET_PATH)
        
        # Create a temporary file for the JSX script
        # delete=False because we need to pass the path to AME, and we'll clean manually or let OS handle temp
        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsx', delete=False, encoding='utf-8') as tmp_file:
            tmp_file.write(jsx_content)
            tmp_jsx_path = tmp_file.name

        logging.info(f"Created temp JSX script: {tmp_jsx_path}")
        
        # Execute AME with the script
        # Usage: "AME.exe" -r "script.jsx"
        cmd = [config.AME_PATH, "-r", tmp_jsx_path]
        
        logging.info(f"Executing AME command: {cmd}")
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        
        print(f"[AME Connector] Job sent to AME: {filename}")
        logging.info(f"AME Output: {result.stdout}")
        
        # Optional: Remove temp file after a short delay or immediately if AME reads it into memory quickly
        # For safety/debugging, we might keep it or just try to delete. 
        # AME usually reads it fast, but race conditions can happen. 
        # Let's attempt deletion but ignore errors.
        try:
            os.remove(tmp_jsx_path)
        except OSError:
            pass

        return True

    except Exception as e:
        logging.error(f"Failed to add file to AME: {file_path}. Error: {e}")
        print(f"Error adding file to AME: {e}")
        return False

def create_ame_job_script(source_file, output_dir, preset_path):
    """
    Generates the ExtendScript (JSX) string to add a file to the AME queue.
    """
    # Normalize paths for JavaScript (escaped backslashes or forward slashes)
    source_file_js = source_file.replace("\\", "/")
    output_dir_js = output_dir.replace("\\", "/")
    preset_path_js = preset_path.replace("\\", "/")
    
    jsx_script = f"""
    var sourceFile = new File("{source_file_js}");
    var outputDir = "{output_dir_js}";
    var presetPath = "{preset_path_js}";
    
    var frontend = app.getFrontend();
    
    if (sourceFile.exists) {{
        // Load the preset
        // Note: addVideoToBatch returns a BatchItem, not just boolean. 
        // 2nd argument is the preset path.
        var job = frontend.addVideoToBatch(sourceFile, presetPath);
        
        if (job) {{
            // Set output path if needed. 
            // AME usually defaults to source location or preset setting, but we can override.
            // job.outputFilePath = outputDir + "/" + sourceFile.name; // This property varies by AME version APIs
            
            // To ensure it encodes to the specific directory, usually mapped in the Preset or via this property.
            // Let's try setting destination if the API supports it properties.
            
            // Start the queue automatically?
            frontend.runBatch();
        }} else {{
            // alert("Failed to add file");
        }}
    }}
    """
    return jsx_script

