"""
Optimized MongoDB Report Consolidation Tool for Crew AI
Handles very large strings efficiently with size limits and metadata storage
"""

from crewai.tools import tool
from typing import List, Dict, Any, Optional
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, PyMongoError
import os
from datetime import datetime
import json
import hashlib
import gzip
import base64


class OptimizedMongoDBReportManager:
    """Manages MongoDB connections and optimized report operations for large strings"""
    
    def __init__(self, max_document_size_mb=15, max_string_preview_kb=2):
        self.client = None
        self.db = None
        self.collection = None
        self.large_content_collection = None
        self.max_document_size_bytes = max_document_size_mb * 1024 * 1024
        self.max_string_preview_bytes = max_string_preview_kb * 1024
        self._connect()
    
    def _connect(self):
        """Establish connection to MongoDB"""
        try:
            connection_string = os.getenv('MONGODB_URI', 'mongodb://localhost:27017/')
            db_name = os.getenv('MONGODB_DB_NAME', 'creaitool_reports')
            collection_name = os.getenv('MONGODB_COLLECTION_NAME', 'consolidated_reports')
            
            self.client = MongoClient(connection_string)
            self.client.admin.command('ping')
            
            self.db = self.client[db_name]
            self.collection = self.db[collection_name]
            self.large_content_collection = self.db[f"{collection_name}_large_content"]
            
        except ConnectionFailure as e:
            raise ConnectionError(f"Failed to connect to MongoDB: {str(e)}")
        except Exception as e:
            raise Exception(f"MongoDB setup error: {str(e)}")
    
    def _compress_string(self, text: str) -> str:
        """Compress large strings using gzip"""
        try:
            compressed = gzip.compress(text.encode('utf-8'))
            return base64.b64encode(compressed).decode('ascii')
        except Exception:
            return text  # Return original if compression fails
    
    def _decompress_string(self, compressed_text: str) -> str:
        """Decompress gzip-compressed strings"""
        try:
            compressed_bytes = base64.b64decode(compressed_text.encode('ascii'))
            return gzip.decompress(compressed_bytes).decode('utf-8')
        except Exception:
            return compressed_text  # Return as-is if decompression fails
    
    def _create_string_hash(self, text: str) -> str:
        """Create a hash for the string content"""
        return hashlib.sha256(text.encode('utf-8')).hexdigest()
    
    def _process_large_string(self, string: str, index: int) -> Dict[str, Any]:
        """Process a potentially large string into optimized storage format"""
        string_length = len(string)
        
        # Create string metadata
        metadata = {
            "index": index,
            "original_length": string_length,
            "content_hash": self._create_string_hash(string)
        }
        
        # Determine storage strategy based on size
        if string_length <= self.max_string_preview_bytes:
            # Small strings: store directly
            metadata.update({
                "storage_type": "inline",
                "content": string,
                "preview": string[:500] if len(string) > 500 else string,
                "truncated": False
            })
        else:
            # Large strings: store separately with preview
            preview = string[:self.max_string_preview_bytes]
            metadata.update({
                "storage_type": "external",
                "preview": preview,
                "truncated": True,
                "truncation_info": f"[TRUNCATED - Original length: {string_length:,} characters]"
            })
            
            # Store full content separately (compressed)
            large_content_doc = {
                "content_hash": metadata["content_hash"],
                "full_content": self._compress_string(string),
                "compressed": True,
                "original_size": string_length,
                "created_at": datetime.utcnow()
            }
            
            try:
                self.large_content_collection.replace_one(
                    {"content_hash": metadata["content_hash"]},
                    large_content_doc,
                    upsert=True
                )
                metadata["external_storage"] = True
            except Exception as e:
                # Fallback: use truncated version only
                metadata.update({
                    "storage_type": "truncated",
                    "external_storage": False,
                    "storage_error": str(e)
                })
        
        # Extract keywords from preview/content
        content_for_keywords = metadata.get("content", metadata["preview"])
        words = [word.strip().lower() for word in content_for_keywords[:1000].split() 
                if len(word.strip()) > 3 and word.strip().isalpha()]
        metadata["keywords"] = words[:10]
        
        return metadata
    
    def store_optimized_report(self, string_list: List[str], report_title: str = None) -> Dict[str, Any]:
        """Store a report with optimized handling of large strings"""
        try:
            # Process each string
            string_metadata = []
            total_original_size = 0
            all_keywords = []
            
            for i, string in enumerate(string_list):
                metadata = self._process_large_string(string, i)
                string_metadata.append(metadata)
                total_original_size += metadata["original_length"]
                all_keywords.extend(metadata["keywords"])
            
            # Create consolidated keywords
            unique_keywords = list(set(all_keywords))[:15]
            
            # Create optimized report data
            report_data = {
                "title": report_title or f"Optimized Report - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                "string_count": len(string_list),
                "string_metadata": string_metadata,
                "total_original_size": total_original_size,
                "keywords": unique_keywords,
                "optimization_stats": {
                    "inline_strings": len([m for m in string_metadata if m["storage_type"] == "inline"]),
                    "external_strings": len([m for m in string_metadata if m["storage_type"] == "external"]),
                    "truncated_strings": len([m for m in string_metadata if m["storage_type"] == "truncated"]),
                    "average_string_size": total_original_size // len(string_list) if string_list else 0
                },
                "created_at": datetime.utcnow(),
                "updated_at": datetime.utcnow()
            }
            
            # Check document size before storing
            estimated_size = len(json.dumps(report_data, default=str))
            if estimated_size > self.max_document_size_bytes:
                raise Exception(f"Report document too large: {estimated_size / (1024*1024):.2f}MB exceeds {self.max_document_size_bytes / (1024*1024):.0f}MB limit")
            
            # Store the report
            result = self.collection.insert_one(report_data)
            
            return {
                "report_id": str(result.inserted_id),
                "document_size_mb": estimated_size / (1024*1024),
                "total_original_size_mb": total_original_size / (1024*1024),
                "compression_ratio": estimated_size / total_original_size if total_original_size > 0 else 1,
                "optimization_stats": report_data["optimization_stats"]
            }
            
        except PyMongoError as e:
            raise Exception(f"Failed to store optimized report: {str(e)}")
    
    def get_full_string_content(self, content_hash: str) -> Optional[str]:
        """Retrieve full content of a large string by its hash"""
        try:
            doc = self.large_content_collection.find_one({"content_hash": content_hash})
            if doc and doc.get("compressed"):
                return self._decompress_string(doc["full_content"])
            elif doc:
                return doc.get("full_content")
            return None
        except Exception:
            return None
    
    def get_similar_reports(self, keywords: List[str], limit: int = 5) -> List[Dict]:
        """Retrieve similar reports based on keywords (optimized version)"""
        try:
            search_query = " ".join(keywords)
            query = {
                "$or": [
                    {"title": {"$regex": search_query, "$options": "i"}},
                    {"keywords": {"$in": keywords}},
                    {"string_metadata.keywords": {"$in": keywords}}
                ]
            }
            
            results = list(self.collection.find(query).sort("created_at", -1).limit(limit))
            
            for result in results:
                result['_id'] = str(result['_id'])
                
            return results
            
        except PyMongoError as e:
            raise Exception(f"Failed to retrieve similar reports: {str(e)}")
    
    def close_connection(self):
        """Close MongoDB connection"""
        if self.client:
            self.client.close()


@tool("Consolidate Large Strings into Report")
def consolidate_large_strings_report(string_list: List[str], report_title: Optional[str] = None, max_preview_kb: int = 2) -> str:
    """
    Consolidate a list of potentially very large strings into a report with optimized storage.
    
    Args:
        string_list: A list of strings to consolidate (can be very large)
        report_title: Optional title for the report
        max_preview_kb: Maximum size in KB for string previews (default: 2KB)
        
    Returns:
        str: A consolidated report with optimized handling of large content
    """
    try:
        if not isinstance(string_list, list):
            raise ValueError("Input must be a list of strings")
        
        if not string_list:
            raise ValueError("Input list cannot be empty")
        
        # Validate that all items are strings
        for item in string_list:
            if not isinstance(item, str):
                raise ValueError(f"All items must be strings, got {type(item)} for value {item}")
        
        # Initialize optimized MongoDB manager
        mongo_manager = OptimizedMongoDBReportManager(
            max_document_size_mb=15,
            max_string_preview_kb=max_preview_kb
        )
        
        try:
            # Store the optimized report
            storage_result = mongo_manager.store_optimized_report(string_list, report_title)
            
            # Search for similar reports using keywords
            all_keywords = []
            for i, string in enumerate(string_list):
                preview = string[:max_preview_kb * 1024]
                words = [word.strip().lower() for word in preview.split() 
                        if len(word.strip()) > 3 and word.strip().isalpha()]
                all_keywords.extend(words[:3])
            
            unique_keywords = list(set(all_keywords))[:10]
            similar_reports = mongo_manager.get_similar_reports(unique_keywords)
            
            # Generate report summary
            summary = _generate_optimized_summary(string_list, similar_reports, storage_result)
            
            # Format the final report
            final_report = f"""
📊 OPTIMIZED CONSOLIDATED REPORT: {report_title or 'Large String Analysis'}
{'=' * 70}

📝 SUMMARY:
{summary}

🔍 SOURCE INPUTS ({len(string_list)} items):
{_format_optimized_source_strings(string_list, max_preview_kb)}

📊 OPTIMIZATION STATISTICS:
- Total Original Size: {storage_result['total_original_size_mb']:.2f}MB
- Stored Document Size: {storage_result['document_size_mb']:.3f}MB
- Compression Ratio: {storage_result['compression_ratio']:.1f}:1
- Inline Strings: {storage_result['optimization_stats']['inline_strings']}
- External Storage: {storage_result['optimization_stats']['external_strings']}
- Truncated Only: {storage_result['optimization_stats']['truncated_strings']}

💡 KNOWLEDGE BASE INSIGHTS:
{_extract_insights_from_similar_reports(similar_reports)}

🏷️  KEY THEMES: {', '.join(unique_keywords[:5])}
📅 Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
🆔 Report ID: {storage_result['report_id']}
            """
            
            return final_report.strip()
            
        finally:
            mongo_manager.close_connection()
            
    except Exception as e:
        return f"Error consolidating large strings report: {str(e)}"


def _generate_optimized_summary(strings: List[str], similar_reports: List[Dict], storage_result: Dict) -> str:
    """Generate an optimized summary for large string reports"""
    total_chars = sum(len(s) for s in strings)
    avg_length = total_chars // len(strings)
    
    # Analyze size distribution
    size_analysis = []
    small_strings = len([s for s in strings if len(s) < 1024])  # < 1KB
    medium_strings = len([s for s in strings if 1024 <= len(s) < 100*1024])  # 1KB-100KB
    large_strings = len([s for s in strings if len(s) >= 100*1024])  # >= 100KB
    
    if small_strings > 0:
        size_analysis.append(f"{small_strings} small strings (<1KB)")
    if medium_strings > 0:
        size_analysis.append(f"{medium_strings} medium strings (1KB-100KB)")
    if large_strings > 0:
        size_analysis.append(f"{large_strings} large strings (≥100KB)")
    
    # Sample content analysis from previews only
    sample_text = ""
    for string in strings:
        sample_text += string[:1000] + " "
        if len(sample_text) > 5000:  # Limit analysis text
            break
    
    common_words = {}
    for word in sample_text.lower().split():
        if len(word) > 3 and word.isalpha():
            common_words[word] = common_words.get(word, 0) + 1
    
    top_themes = sorted(common_words.items(), key=lambda x: x[1], reverse=True)[:5]
    theme_text = ", ".join([theme[0] for theme in top_themes])
    
    # Knowledge base context
    kb_context = ""
    if similar_reports:
        kb_context = f" Analysis of {len(similar_reports)} similar reports suggests this content aligns with established patterns in the knowledge base."
    
    summary = f"""This optimized report consolidates {len(strings)} strings with a total size of {total_chars / (1024*1024):.2f}MB (average: {avg_length:,} characters per string).

Size Distribution: {', '.join(size_analysis) if size_analysis else 'All strings are small'}

Storage Optimization: Achieved {storage_result['compression_ratio']:.1f}:1 compression ratio, reducing storage from {storage_result['total_original_size_mb']:.2f}MB to {storage_result['document_size_mb']:.3f}MB.

Primary themes identified: {theme_text}.{kb_context}

This content appears to contain substantial textual information requiring intelligent consolidation and optimized storage strategies."""
    
    return summary


def _format_optimized_source_strings(strings: List[str], max_preview_kb: int = 2) -> str:
    """Format source strings with size-aware truncation"""
    formatted = []
    max_preview_chars = max_preview_kb * 1024
    
    for i, string in enumerate(strings, 1):
        length = len(string)
        
        if length <= max_preview_chars:
            preview = string
            size_info = f"({length:,} chars)"
        else:
            preview = string[:max_preview_chars] + f"... [TRUNCATED from {length:,} total characters]"
            size_info = f"({length:,} chars, showing first {max_preview_kb}KB)"
        
        # Further truncate for display if still too long
        if len(preview) > 200:
            display_preview = preview[:200] + "..."
        else:
            display_preview = preview
        
        formatted.append(f"{i}. {size_info} {display_preview}")
    
    return "\n".join(formatted)


def _extract_insights_from_similar_reports(similar_reports: List[Dict]) -> str:
    """Extract insights from similar reports (optimized version)"""
    if not similar_reports:
        return "No similar reports found in knowledge base. This appears to be a unique large-scale consolidation request."
    
    insights = []
    insights.append(f"Found {len(similar_reports)} similar reports in the knowledge base:")
    
    for i, report in enumerate(similar_reports[:3], 1):
        title = report.get('title', 'Untitled Report')
        created = report.get('created_at', 'Unknown date')
        if isinstance(created, datetime):
            created = created.strftime('%Y-%m-%d')
        
        # Include optimization stats if available
        opt_stats = report.get('optimization_stats', {})
        size_info = ""
        if opt_stats:
            total_mb = report.get('total_original_size', 0) / (1024*1024)
            size_info = f" ({total_mb:.1f}MB, {opt_stats.get('string_count', 0)} strings)"
        
        insights.append(f"{i}. {title}{size_info} (Created: {created})")
    
    if len(similar_reports) > 3:
        insights.append(f"... and {len(similar_reports) - 3} more similar large-content reports")
    
    insights.append("\nThis suggests large-scale text consolidation is a recurring need, indicating the importance of optimized storage strategies.")
    
    return "\n".join(insights)


# Keep the original search function for compatibility
@tool("Search Knowledge Base")
def search_knowledge_base(keywords: List[str], limit: int = 10) -> str:
    """
    Search the MongoDB knowledge base for reports matching given keywords.
    """
    try:
        if not isinstance(keywords, list):
            keywords = [str(keywords)]
        
        mongo_manager = OptimizedMongoDBReportManager()
        
        try:
            results = mongo_manager.get_similar_reports(keywords, limit)
            
            if not results:
                return f"No reports found matching keywords: {', '.join(keywords)}"
            
            formatted_results = [f"🔍 KNOWLEDGE BASE SEARCH RESULTS ({len(results)} found)"]
            formatted_results.append("=" * 50)
            
            for i, result in enumerate(results, 1):
                title = result.get('title', 'Untitled Report')
                created = result.get('created_at', 'Unknown date')
                if isinstance(created, datetime):
                    created = created.strftime('%Y-%m-%d %H:%M:%S')
                
                # Include size information if available
                total_size = result.get('total_original_size', 0)
                string_count = result.get('string_count', 0)
                size_info = f" ({total_size / (1024*1024):.1f}MB, {string_count} strings)" if total_size > 0 else ""
                
                formatted_results.append(f"{i}. {title}{size_info}")
                formatted_results.append(f"   Created: {created}")
                
                # Show optimization stats if available
                opt_stats = result.get('optimization_stats', {})
                if opt_stats:
                    formatted_results.append(f"   Storage: {opt_stats.get('inline_strings', 0)} inline, {opt_stats.get('external_strings', 0)} external")
                
                formatted_results.append("")
            
            return "\n".join(formatted_results)
            
        finally:
            mongo_manager.close_connection()
            
    except Exception as e:
        return f"Error searching knowledge base: {str(e)}" 