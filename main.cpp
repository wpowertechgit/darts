#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>
#include <random>
#include <sstream>
#include <string>
#include <vector>

using namespace std;

namespace
{
const double kPi = 3.14159265358979323846;
const int kBoardWidth = 320;
const int kBoardHeight = 320;
const double kLauncherY = 366.0;

struct Player
{
    string name;
    int remaining = 501;
};

struct ScoreResult
{
    int base = 0;
    int multiplier = 0;
    int total = 0;
    string label = "MISS";
};

struct ThrowOutcome
{
    string player_name;
    double launch_x = 0.0;
    double launch_y = kLauncherY;
    double target_x = 0.0;
    double target_y = 0.0;
    double land_x = 0.0;
    double land_y = 0.0;
    double angle_degrees = 0.0;
    double power_percent = 0.0;
    double travel_distance = 0.0;
    double angle_error = 0.0;
    double distance_error = 0.0;
    int remaining_before = 0;
    int remaining_after = 0;
    int applied_score = 0;
    bool valid = true;
    bool finished = false;
    bool game_over = false;
    ScoreResult score;
    string message;
};

string trim(const string &value)
{
    size_t start = 0;
    while (start < value.size() && isspace(static_cast<unsigned char>(value[start])))
    {
        ++start;
    }

    size_t end = value.size();
    while (end > start && isspace(static_cast<unsigned char>(value[end - 1])))
    {
        --end;
    }

    return value.substr(start, end - start);
}

vector<string> split(const string &value, char delimiter)
{
    vector<string> parts;
    string current;
    for (char ch : value)
    {
        if (ch == delimiter)
        {
            parts.push_back(current);
            current.clear();
        }
        else
        {
            current.push_back(ch);
        }
    }
    parts.push_back(current);
    return parts;
}

string escapeJson(const string &value)
{
    string escaped;
    for (char ch : value)
    {
        switch (ch)
        {
        case '\\':
            escaped += "\\\\";
            break;
        case '"':
            escaped += "\\\"";
            break;
        case '\n':
            escaped += "\\n";
            break;
        case '\r':
            escaped += "\\r";
            break;
        case '\t':
            escaped += "\\t";
            break;
        default:
            escaped.push_back(ch);
            break;
        }
    }
    return escaped;
}

string jsonString(const string &value)
{
    return "\"" + escapeJson(value) + "\"";
}

double clampValue(double value, double low, double high)
{
    return max(low, min(high, value));
}

class DartBoard
{
  public:
    ScoreResult score(double x, double y) const
    {
        const double dx = x - center_x_;
        const double dy = y - center_y_;
        const double radius = sqrt(dx * dx + dy * dy);

        if (radius > outer_double_radius_)
        {
            return ScoreResult{};
        }

        if (radius <= inner_bull_radius_)
        {
            return {50, 1, 50, "BULL"};
        }

        if (radius <= outer_bull_radius_)
        {
            return {25, 1, 25, "OUTER BULL"};
        }

        double angle = atan2(dx, -dy);
        if (angle < 0.0)
        {
            angle += 2.0 * kPi;
        }

        const int sector_index = static_cast<int>((angle + (sector_angle_ / 2.0)) / sector_angle_) % 20;
        const int base = sector_values_[sector_index];

        if (radius >= inner_double_radius_)
        {
            return {base, 2, base * 2, "D" + to_string(base)};
        }

        if (radius >= inner_triple_radius_ && radius <= outer_triple_radius_)
        {
            return {base, 3, base * 3, "T" + to_string(base)};
        }

        return {base, 1, base, to_string(base)};
    }

  private:
    const double center_x_ = 160.0;
    const double center_y_ = 160.0;
    const double inner_bull_radius_ = 6.0;
    const double outer_bull_radius_ = 12.0;
    const double inner_triple_radius_ = 69.0;
    const double outer_triple_radius_ = 77.0;
    const double inner_double_radius_ = 114.0;
    const double outer_double_radius_ = 122.0;
    const double sector_angle_ = 2.0 * kPi / 20.0;
    const int sector_values_[20] = {20, 1, 18, 4, 13, 6, 10, 15, 2, 17,
                                    3, 19, 7, 16, 8, 11, 14, 9, 12, 5};
};

class DartsGame
{
  public:
    DartsGame() : rng_(random_device{}())
    {
    }

    void init(const vector<string> &names)
    {
        players_.clear();
        finish_order_.clear();
        current_index_ = 0;

        for (const string &raw_name : names)
        {
            const string name = trim(raw_name);
            if (!name.empty())
            {
                players_.push_back({name, 501});
            }
        }

        if (players_.empty())
        {
            players_.push_back({"Player 1", 501});
        }
    }

    bool empty() const
    {
        return players_.empty();
    }

    string currentPlayerName() const
    {
        if (players_.empty())
        {
            return "";
        }
        return players_[current_index_].name;
    }

    string buildStateJson(const string &type, const string &message, const ThrowOutcome *throw_outcome = nullptr) const
    {
        ostringstream out;
        out << fixed << setprecision(2);
        out << "{";
        out << "\"ok\":true,";
        out << "\"type\":" << jsonString(type) << ",";
        out << "\"message\":" << jsonString(message) << ",";

        if (throw_outcome != nullptr)
        {
            out << "\"player\":" << jsonString(throw_outcome->player_name) << ",";
            out << "\"launch\":{\"x\":" << throw_outcome->launch_x << ",\"y\":" << throw_outcome->launch_y << "},";
            out << "\"target\":{\"x\":" << throw_outcome->target_x << ",\"y\":" << throw_outcome->target_y << "},";
            out << "\"land\":{\"x\":" << throw_outcome->land_x << ",\"y\":" << throw_outcome->land_y << "},";
            out << "\"power\":{\"percent\":" << throw_outcome->power_percent
                << ",\"band\":" << jsonString(powerBandName(throw_outcome->power_percent / 100.0))
                << ",\"distance\":" << throw_outcome->travel_distance << "},";
            out << "\"throw_input\":{\"angle_degrees\":" << throw_outcome->angle_degrees
                << ",\"angle_error\":" << throw_outcome->angle_error
                << ",\"distance_error\":" << throw_outcome->distance_error << "},";
            out << "\"score\":{\"base\":" << throw_outcome->score.base << ",\"multiplier\":" << throw_outcome->score.multiplier
                << ",\"total\":" << throw_outcome->score.total << ",\"label\":" << jsonString(throw_outcome->score.label) << "},";
            out << "\"turn\":{\"valid\":" << (throw_outcome->valid ? "true" : "false")
                << ",\"remaining_before\":" << throw_outcome->remaining_before
                << ",\"remaining_after\":" << throw_outcome->remaining_after
                << ",\"applied_score\":" << throw_outcome->applied_score
                << ",\"finished\":" << (throw_outcome->finished ? "true" : "false")
                << ",\"game_over\":" << (throw_outcome->game_over ? "true" : "false") << "},";
        }

        out << "\"game\":{\"over\":" << (players_.empty() ? "true" : "false")
            << ",\"current_player\":" << jsonString(currentPlayerName())
            << ",\"players_left\":" << players_.size() << "},";

        out << "\"players\":[";
        for (size_t i = 0; i < players_.size(); ++i)
        {
            if (i > 0)
            {
                out << ",";
            }
            out << "{\"name\":" << jsonString(players_[i].name)
                << ",\"remaining\":" << players_[i].remaining << "}";
        }
        out << "],";

        out << "\"finished_order\":[";
        for (size_t i = 0; i < finish_order_.size(); ++i)
        {
            if (i > 0)
            {
                out << ",";
            }
            out << jsonString(finish_order_[i]);
        }
        out << "]";
        out << "}";
        return out.str();
    }

    ThrowOutcome throwDart(double launcher_x, double angle_degrees, double power_percent)
    {
        ThrowOutcome outcome;
        if (players_.empty())
        {
            outcome.message = "The game is already over.";
            outcome.valid = false;
            outcome.game_over = true;
            return outcome;
        }

        Player &player = players_[current_index_];
        outcome.player_name = player.name;
        outcome.launch_x = clampValue(launcher_x, 28.0, kBoardWidth - 28.0);
        outcome.launch_y = kLauncherY;
        outcome.angle_degrees = clampValue(angle_degrees, -70.0, 70.0);
        outcome.power_percent = clampValue(power_percent, 0.0, 100.0);

        const double power_ratio = outcome.power_percent / 100.0;
        const double ideal_distance = 72.0 + pow(power_ratio, 1.12) * 320.0;
        const double distance_wobble = randomOffset(distanceSpread(power_ratio));
        const double angle_wobble = randomOffset(angleSpread(power_ratio));
        const double actual_distance = max(30.0, ideal_distance + distance_wobble);
        const double actual_angle = outcome.angle_degrees + angle_wobble;
        const double ideal_radians = outcome.angle_degrees * kPi / 180.0;
        const double actual_radians = actual_angle * kPi / 180.0;

        outcome.travel_distance = actual_distance;
        outcome.angle_error = angle_wobble;
        outcome.distance_error = distance_wobble;
        outcome.target_x = clampValue(outcome.launch_x + sin(ideal_radians) * ideal_distance, 0.0, kBoardWidth - 1.0);
        outcome.target_y = clampValue(outcome.launch_y - cos(ideal_radians) * ideal_distance, 0.0, kBoardHeight - 1.0);
        outcome.land_x = clampValue(outcome.launch_x + sin(actual_radians) * actual_distance, 0.0, kBoardWidth - 1.0);
        outcome.land_y = clampValue(outcome.launch_y - cos(actual_radians) * actual_distance, 0.0, kBoardHeight - 1.0);
        outcome.score = board_.score(outcome.land_x, outcome.land_y);
        outcome.remaining_before = player.remaining;
        outcome.valid = outcome.score.total <= player.remaining;
        outcome.applied_score = outcome.valid ? outcome.score.total : 0;
        if (outcome.valid)
        {
            player.remaining -= outcome.applied_score;
        }
        outcome.remaining_after = player.remaining;

        ostringstream message;
        if (!outcome.valid)
        {
            message << player.name << " busts with " << outcome.score.label << " (" << outcome.score.total
                    << "). Remaining score stays at " << player.remaining << ".";
        }
        else if (outcome.score.total == 0)
        {
            message << player.name << " misses the scoring area on a " << powerBandName(power_ratio) << " throw.";
        }
        else
        {
            message << player.name << " hits " << outcome.score.label << " for " << outcome.score.total
                    << " on a " << powerBandName(power_ratio) << " throw.";
        }

        if (player.remaining == 0)
        {
            outcome.finished = true;
            finish_order_.push_back(player.name);
            message << " " << player.name << " finishes the leg.";

            players_.erase(players_.begin() + current_index_);
            if (players_.empty())
            {
                outcome.game_over = true;
                current_index_ = 0;
                message << " Everybody is done.";
            }
            else if (current_index_ >= static_cast<int>(players_.size()))
            {
                current_index_ = 0;
            }
        }
        else if (!players_.empty())
        {
            current_index_ = (current_index_ + 1) % static_cast<int>(players_.size());
        }

        outcome.message = message.str();
        outcome.game_over = players_.empty();
        return outcome;
    }

  private:
    double randomOffset(double spread)
    {
        if (spread <= 0.0)
        {
            return 0.0;
        }

        normal_distribution<double> distribution(0.0, spread);
        return distribution(rng_);
    }

    double distanceSpread(double power_ratio) const
    {
        if (power_ratio < 0.34)
        {
            return 4.0;
        }
        if (power_ratio < 0.72)
        {
            return 7.0;
        }
        return 10.0;
    }

    double angleSpread(double power_ratio) const
    {
        if (power_ratio < 0.34)
        {
            return 1.2;
        }
        if (power_ratio < 0.72)
        {
            return 2.0;
        }
        return 3.0;
    }

    string powerBandName(double power_ratio) const
    {
        if (power_ratio < 0.34)
        {
            return "green";
        }
        if (power_ratio < 0.72)
        {
            return "orange";
        }
        return "red";
    }

    DartBoard board_;
    vector<Player> players_;
    vector<string> finish_order_;
    int current_index_ = 0;
    mt19937 rng_;
};

string buildErrorJson(const string &message)
{
    return string("{\"ok\":false,\"message\":") + jsonString(message) + "}";
}

bool startsWith(const string &value, const string &prefix)
{
    return value.size() >= prefix.size() && value.compare(0, prefix.size(), prefix) == 0;
}

int runProtocolMode()
{
    DartsGame game;
    string line;

    while (getline(cin, line))
    {
        line = trim(line);
        if (line.empty())
        {
            continue;
        }

        if (line == "QUIT")
        {
            break;
        }

        if (startsWith(line, "INIT "))
        {
            const vector<string> names = split(line.substr(5), '|');
            game.init(names);
            cout << game.buildStateJson("state", "Game ready.") << endl;
            continue;
        }

        if (startsWith(line, "THROW "))
        {
            istringstream input(line.substr(6));
            double launcher_x = 0.0;
            double angle = 0.0;
            double power = 0.0;
            if (!(input >> launcher_x >> angle >> power))
            {
                cout << buildErrorJson("THROW expects: launcher_x angle power") << endl;
                continue;
            }

            const ThrowOutcome outcome = game.throwDart(launcher_x, angle, power);
            cout << game.buildStateJson("throw", outcome.message, &outcome) << endl;
            continue;
        }

        cout << buildErrorJson("Unknown command.") << endl;
    }

    return 0;
}

int runConsoleMode()
{
    cout << "C++ darts mini game" << endl;
    cout << "Board size is " << kBoardWidth << "x" << kBoardHeight << "." << endl;
    cout << "Enter launch position, angle, and power." << endl;

    int count = 0;
    cout << "How many players? ";
    if (!(cin >> count) || count <= 0)
    {
        cerr << "Invalid player count." << endl;
        return 1;
    }

    vector<string> names;
    names.reserve(static_cast<size_t>(count));
    cout << "Enter player names:" << endl;
    for (int i = 0; i < count; ++i)
    {
        string name;
        cin >> name;
        names.push_back(name);
    }

    DartsGame game;
    game.init(names);

    while (!game.empty())
    {
        cout << endl;
        cout << game.currentPlayerName() << " to throw." << endl;
        cout << "Enter launch_x angle power (or q to quit): ";

        string token;
        if (!(cin >> token))
        {
            break;
        }

        if (token == "q" || token == "Q")
        {
            break;
        }

        istringstream x_stream(token);
        double launch_x = 0.0;
        double angle = 0.0;
        double power = 0.0;
        if (!(x_stream >> launch_x) || !(cin >> angle) || !(cin >> power))
        {
            cerr << "Please enter values like: 160 -12 68" << endl;
            cin.clear();
            cin.ignore(numeric_limits<streamsize>::max(), '\n');
            continue;
        }

        const ThrowOutcome outcome = game.throwDart(launch_x, angle, power);
        cout << outcome.message << endl;
        cout << "Landing point: (" << fixed << setprecision(2) << outcome.land_x << ", " << outcome.land_y << ")" << endl;
        cout << "Scores left:" << endl;
        cout << game.buildStateJson("state", "Snapshot") << endl;
    }

    cout << "Game over." << endl;
    return 0;
}
} // namespace

int main(int argc, char *argv[])
{
    if (argc > 1 && string(argv[1]) == "--protocol")
    {
        return runProtocolMode();
    }

    return runConsoleMode();
}
