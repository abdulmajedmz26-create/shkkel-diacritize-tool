import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.ArrayList;
import java.util.Base64;
import java.util.List;
import java.util.Map;
import org.languagetool.JLanguageTool;
import org.languagetool.Languages;
import org.languagetool.rules.RuleMatch;

/** يقرأ نصًا (base64) في كل سطر، ويكتب ملاحظات التدقيق (JSON بصيغة base64) في سطر. */
public class Checker {
  public static void main(String[] args) throws Exception {
    var tool = new JLanguageTool(Languages.getLanguageForShortCode("ar"));
    var json = new ObjectMapper();
    var in = new BufferedReader(new InputStreamReader(System.in));
    String line;
    while ((line = in.readLine()) != null) {
      String text = new String(Base64.getDecoder().decode(line), "UTF-8");
      List<Object> issues = new ArrayList<>();
      for (RuleMatch match : tool.check(text)) {
        List<String> options = match.getSuggestedReplacements();
        String flagged = text.substring(match.getFromPos(), match.getToPos());
        if (options.isEmpty() && !flagged.matches("(?s).*\\p{IsArabic}.*")) {
          continue;  // كلمات أجنبية وعلامات سليمة لا بديل لها
        }
        issues.add(Map.of(
            "from", match.getFromPos(),
            "to", match.getToPos(),
            "rule", match.getRule().getId(),
            "message", match.getMessage().replaceAll("</?suggestion>", ""),
            "options", options.subList(0, Math.min(4, options.size()))));
      }
      System.out.println(Base64.getEncoder().encodeToString(json.writeValueAsBytes(issues)));
    }
  }
}
